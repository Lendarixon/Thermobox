"""CPU-only integration gates. No Vulkan initialization belongs in tests.

Population bands deliberately cover different CPU/counter RNG streams and the
baseline GPU's reduced planning/knowledge mechanics: early alive counts within
20% of initial population, births within max(4, 50% of CPU births). These are
statistical smoke gates, not a claim of long-horizon trajectory equivalence.
"""
import numpy as np
import pytest

from gpu import layout
from gpu.gpu_sim import GpuSim
from thermobox.contracts import WorldConfig, A_REACT, A_EXPLORE, AGENT_FIELDS
from thermobox.sim import Sim


@pytest.fixture(scope='module', autouse=True)
def cpu_backend():
    layout.init('cpu')
    assert layout._INIT['arch'] == 'cpu'


def config(n=32, cap=64, seed=1):
    return WorldConfig(seed=seed, n_agents=n, max_agents=cap, width=8, height=8)


def test_roundtrip_checkpoint():
    cpu = Sim(config())
    for _ in range(3):
        cpu.step()
    cpu.a['inv_cid'][2, 0] = cpu.food_cid
    cpu.a['inv_qty'][2, 0] = 1.25
    cpu.a['m_kind'][1, 0] = 4
    cpu.a['m_subj'][1, 0] = 6
    cpu.a['age_ticks'][0] = 123
    gpu = GpuSim.from_cpu_sim(cpu)
    assert gpu.tick == cpu.tick == 3
    arrays = gpu.to_cpu_arrays()
    for name in AGENT_FIELDS:
        np.testing.assert_array_equal(arrays[name], cpu.a[name], err_msg=name)
        assert arrays[name].dtype == cpu.a[name].dtype
    for name in ('stock', 'cap', 'bio', 'terrain', 'waste_cid', 'waste_qty'):
        np.testing.assert_array_equal(gpu.st.cells[name].to_numpy(), getattr(cpu.eco, name))
    np.testing.assert_array_equal(gpu.tables.mass[:cpu.chem.n_compounds],
                                  [cpu.chem.mass(c) for c in range(cpu.chem.n_compounds)])
    assert gpu.chem is not cpu.chem
    assert gpu.snapshot()['n_alive'] == cpu.a['alive'].sum()


@pytest.mark.parametrize('n,cap', [(0, 1), (1, 1), (40, 40)])
def test_run_boundaries_and_conservation(n, cap):
    gpu = GpuSim(config(n, cap), cap)
    rows = gpu.run(12, sync_every=5)
    assert [row['tick'] for row in rows] == [5, 10, 12]
    arrays = gpu.to_cpu_arrays()
    assert np.all(arrays['energy'] >= 0)
    assert np.all(arrays['inv_qty'] >= 0)
    assert np.all(gpu.st.cells['stock'].to_numpy() >= 0)
    assert abs(gpu.ledger()['mass_drift']) < 1e-3
    assert rows[-1]['alive'] == np.count_nonzero(arrays['alive'])
    assert rows[-1]['births'] >= 0
    assert 0 <= rows[-1]['gini_energy'] <= 1


def test_no_host_access_in_step(monkeypatch):
    gpu = GpuSim(config(8, 16))
    field_type = type(gpu.st.agents['alive'])
    def forbidden(*args, **kwargs):
        raise AssertionError('host field access in step')
    # Includes scalar __getitem__/__setitem__ and nested life/social wrappers.
    with monkeypatch.context() as patch:
        patch.setattr(field_type, 'to_numpy', forbidden)
        patch.setattr(field_type, '__getitem__', forbidden)
        patch.setattr(field_type, '__setitem__', forbidden)
        patch.setattr(__import__('taichi'), 'sync', forbidden)
        gpu.step()
    assert gpu.snapshot()['tick'] == 1


def test_determinism():
    first = GpuSim(config(24, 48, 7))
    second = GpuSim(config(24, 48, 7))
    first.run(16, sync_every=8)
    second.run(16, sync_every=8)
    a, b = first.to_cpu_arrays(), second.to_cpu_arrays()
    for key in a:
        np.testing.assert_array_equal(a[key], b[key], err_msg=key)


def test_cpu_population_band():
    cpu = Sim(config(80, 160, 3))
    gpu = GpuSim.from_cpu_sim(cpu)
    for _ in range(5):
        for _ in range(24):
            cpu.step()
        row = gpu.run(24, sync_every=8)[-1]
        assert abs(row['n_alive'] - np.count_nonzero(cpu.a['alive'])) <= 16
        assert abs(row['births'] - cpu.births) <= max(4, .5 * cpu.births)
        assert abs(gpu._last_ledger['mass_drift']) < 1e-3


def test_bridge_transaction_conserves():
    cpu = Sim(config(1, 4))
    cpu.a['inv_cid'][0, :2] = [0, 1]
    cpu.a['inv_qty'][0, :2] = 4
    cpu.a['energy'][0] = 500
    cpu._mass_initial = cpu._mass_total()
    cpu._energy_boundary = float(cpu.a['energy'].sum(dtype=np.float64))
    cpu._initial_chemical = cpu._chemical_energy()
    gpu = GpuSim.from_cpu_sim(cpu)
    gpu.st.agents['last_action'][0] = A_EXPLORE
    # id=1 becomes a decider at tick 3.
    gpu.bridge.collect(3)
    assert int(gpu.bridge.count[None]) == 1
    before = gpu.ledger()  # syncs and applies the queued request
    assert gpu.bridge.applied == 1
    assert int(gpu.bridge.count[None]) == 0
    assert abs(before['mass_drift']) < 1e-6
    assert abs(before['energy_balance_err']) < .01
    arrays = gpu.to_cpu_arrays()
    assert np.any(arrays['inv_cid'][0] >= cpu.chem.n_compounds)
    assert gpu.tables.filled == gpu.chem.n_compounds
    for c in arrays['inv_cid'][0]:
        if c >= 0:
            assert gpu.fields['mass'][int(c)] == pytest.approx(gpu.chem.mass(int(c)))
    # Every module sees new atom rows, not just the primary PropertyTables.
    gpu.run(3, sync_every=3)
    assert abs(gpu._last_ledger['mass_drift']) < 1e-3


def test_bridge_stale_and_bounded():
    cfg = config(600, 600)
    cfg.decide_period = 1
    cfg.gpu_reactions_per_tick = 3
    cfg.gpu_queue_capacity = 4
    gpu = GpuSim(cfg)
    gpu.st.agents['last_action'].from_numpy(np.full(600, A_REACT, np.int32))
    gpu.bridge.collect(1)
    gpu.bridge.collect(2)
    assert int(gpu.bridge.count[None]) == 4
    assert int(gpu.bridge.dropped[None]) == 1196
    # A reused row is rejected even when still alive.
    ids = gpu.st.agents['id'].to_numpy()
    ids[:4] += 100
    gpu.st.agents['id'].from_numpy(ids)
    assert gpu.bridge.sync() == 0
    assert gpu.bridge.stale == 4
    assert int(gpu.bridge.count[None]) == 0


def test_validation():
    with pytest.raises(ValueError):
        GpuSim(config(10, 5))
    cfg = config()
    cfg.physics = True
    with pytest.raises(ValueError, match='baseline'):
        GpuSim(cfg)


def test_parallel_birth_allocation_is_stable():
    cpu = Sim(config(320, 640, 13))
    cpu.a['age_ticks'][:320] = 100
    cpu.a['energy'][:320] = 400
    cpu._energy_boundary = float(cpu.a['energy'].sum(dtype=np.float64))
    first, second = GpuSim.from_cpu_sim(cpu), GpuSim.from_cpu_sim(cpu)
    first.run(12, sync_every=12)
    second.run(12, sync_every=12)
    a, b = first.to_cpu_arrays(), second.to_cpu_arrays()
    assert first.births > 0
    assert first.births == second.births
    for name in a:
        np.testing.assert_array_equal(a[name], b[name], err_msg=name)
    assert len(np.unique(a['id'][a['alive']])) == np.count_nonzero(a['alive'])
    assert abs(first._last_ledger['mass_drift']) < 1e-3


def test_cli_artifacts(tmp_path):
    import csv
    from headless_gpu import main
    assert main(['--agents', '8', '--ticks', '3', '--seed', '7',
                 '--sync-every', '2', '--out', str(tmp_path)]) == 0
    with (tmp_path / 'metrics.csv').open(encoding='ascii', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert [int(row['tick']) for row in rows] == [0, 2, 3]
    text = (tmp_path / 'report.md').read_text(encoding='ascii')
    assert 'conservation' in text and '"backend": "cpu"' in text
