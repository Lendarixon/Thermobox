"""Shared 200k-agent, 20-tick smoke. Vulkan requires gpu_run.py.

Run each smoke_gN.py directly for its CPU reference, then exclusively through
scripts/gpu_run.py for Vulkan. JSON artifacts record invariants and statistics.
No GPU launch occurs on import, and missing CPU evidence fails before ti.init.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
import taichi as ti
from gpu import layout
from gpu.verify_support import world, atoms, energy_heat
from thermobox.contracts import A_OFFER, A_ACCEPT, A_SEIZE, K_PLACE, K_PROP

SMOKE_N = int(os.environ.get('THERMOBOX_SMOKE_N', '200000'))
SUFFIX = '' if SMOKE_N == 200000 else '_n%d' % SMOKE_N
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'gpu' / 'verify_results'


def _preflight():
    lock = ROOT / 'logs' / 'gpu.lock'
    if (not lock.exists() or os.environ.get('THERMOBOX_GPU') != '1'
            or lock.read_text().strip() != os.environ.get('THERMOBOX_LOCK_PID', '?')):
        raise RuntimeError('Vulkan smoke must be a direct child of scripts/gpu_run.py')
    launcher = Path('C:/Users/ninja/Desktop') / '\u043f\u0440\u043e\u0435\u043a\u0442 \u0431\u0431\u0431' / 'local_llm_pool' / 'launch.py'
    result = subprocess.run([sys.executable, str(launcher), 'status'], capture_output=True,
                            text=True, timeout=15)
    if result.returncode or result.stdout.strip() != 'Stopped':
        raise RuntimeError('LLM preflight did not report Stopped: ' + result.stdout + result.stderr)
    # The runner checks known games. Also require process command lines so an
    # unlisted Python GPU workload cannot silently pass the preflight.
    result = subprocess.run(['powershell', '-NoProfile', '-Command',
        "$ErrorActionPreference='Stop'; Get-CimInstance Win32_Process | "
        "Select-Object Name,ProcessId,CommandLine | ConvertTo-Json -Compress"],
        capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise RuntimeError('Cannot inspect processes; GPU preflight failed: ' + result.stderr)
    processes = json.loads(result.stdout)
    for process in processes:
        name = process['Name'].lower()
        cmd = (process['CommandLine'] or '').lower()
        if any(token in name for token in ('llama', 'ollama', 'lmstudio', 'ddlc', 'eternum',
                                            'steam', 'unreal', 'blender', 'obs64')):
            raise RuntimeError('GPU busy: ' + name)
        if 'python' in name and any(tok in cmd for tok in (
                'emode_mcp.py', 'gpu_run.py', 'smoke_', '-m pytest', 'headless.py', 'emerge_probe.py',
                'windowsapps\python3.exe', 'phys_diag.py', 'planet_run.py', 'program_toy_world.py', 'diag_scale.py', 'diag_density.py', 'diag_planetcap.py', 'codex_run.py', 'codex-runtimes')):
            continue  # known non-GPU workloads (MCP server, our CPU-only tests/sims, the runner chain)
        if 'python' in name and process['ProcessId'] not in (os.getpid(), os.getppid()):
            # Other Python workloads need independent inspection before running.
            raise RuntimeError('Unverified Python process: ' + str(process['ProcessId']) + ' ' + cmd)


def _bins(st, a):
    live = np.flatnonzero(a['alive'])
    cells = a['y'][live].astype(np.int32) * st.width + a['x'][live]
    order = np.argsort(cells, kind='stable')
    indices = np.zeros(st.n_cap, np.int32)
    indices[:len(live)] = live[order]
    starts = np.zeros(st.n_cells + 1, np.int32)
    starts[1:] = np.cumsum(np.bincount(cells, minlength=st.n_cells))
    st.cell_start.from_numpy(starts)
    st.cell_agents.from_numpy(indices)


def _chemical_energy(st, chem, eco):
    ex = np.asarray([chem.exergy_value(cid) for cid in range(chem.n_compounds)])
    total = float(st.cells['stock'].to_numpy().sum(axis=0, dtype=np.float64) @ ex[:st.n_elements])
    total += float(st.cells['bio'].to_numpy().sum(axis=0, dtype=np.float64) @ ex[eco.bio_cids])
    for fields, ck, qk in ((st.agents, 'inv_cid', 'inv_qty'), (st.cells, 'waste_cid', 'waste_qty')):
        cid, qty = fields[ck].to_numpy(), fields[qk].to_numpy()
        valid = cid >= 0
        total += float(np.sum(ex[cid[valid]] * qty[valid]))
    return total


def run(card):
    backend = 'vulkan' if os.environ.get('THERMOBOX_GPU') == '1' else 'cpu'
    result_path = OUT / f'{card}_{backend}{SUFFIX}.json'
    reference_path = OUT / f'{card}_cpu{SUFFIX}.json'
    reference = None
    if backend == 'vulkan':
        _preflight()
        reference = json.loads(reference_path.read_text())
        if reference.get('card') != card or reference.get('ticks') != 20:
            raise RuntimeError('Missing matching CPU smoke evidence')
    layout.init(backend)
    cfg, chem, eco, st, a = world(n=SMOKE_N + 512, alive=SMOKE_N, width=64, height=64, seed=13)
    food = int(eco.bio_cids[0])
    a['inv_cid'][:SMOKE_N, 0] = food
    a['inv_qty'][:SMOKE_N, 0] = 3
    a['inv_cid'][:SMOKE_N, 1] = np.arange(SMOKE_N) % cfg.n_elements
    a['inv_qty'][:SMOKE_N, 1] = .25
    a['age_ticks'][:SMOKE_N] = 100
    # A valid yield belief drives real consumption in G3.
    prop_slot = hash((food, K_PROP)) % 8 * 4
    a['m_kind'][:SMOKE_N, prop_slot] = K_PROP
    a['m_subj'][:SMOKE_N, prop_slot] = food
    a['m_val'][:SMOKE_N, prop_slot] = [0, 8, 0]
    a['m_conf'][:SMOKE_N, prop_slot] = 1
    if card == 'g3':
        a['energy'][:SMOKE_N] = 30
    if card == 'g5':
        a['last_action'][:SMOKE_N] = np.where(np.arange(SMOKE_N) % 7 == 0, A_SEIZE,
            np.where(np.arange(SMOKE_N) % 2 == 0, A_OFFER, A_ACCEPT))
    st.upload_agents(a)
    _bins(st, a)
    metrics = None
    if card == 'g1':
        from gpu import k_ecology
        engine = k_ecology.build(st, cfg, chem=chem)
        advance = lambda tick: engine.step(tick)
    elif card == 'g2':
        from gpu import k_life
        engine = k_life.build(st, cfg, chem=chem)
        advance = lambda tick: engine.step(tick)
    elif card == 'g3':
        from gpu import k_decide
        engine = k_decide.build(st, cfg, chem=chem, eco=eco)
        advance = lambda tick: engine.step(tick)
    elif card == 'g4':
        from gpu import k_know
        engine = k_know.build(st, cfg)
        def advance(tick):
            engine.observe_places(tick=tick)
            engine.exchange(tick=tick)
            engine.compress(tick=tick)
    elif card == 'g5':
        from gpu import k_social
        engine = k_social.build(st, cfg, chem=chem)
        advance = lambda tick: engine.step(tick)
    elif card == 'g6':
        from gpu import metrics_k
        from gpu.tables import PropertyTables
        tables = PropertyTables(256, chem)
        fields = tables.allocate_fields()
        tables.upload(fields)
        engine = metrics_k.build(st)
        advance = lambda tick: engine.snapshot(tick=tick)
        for key, expected in tables.as_dict().items():
            np.testing.assert_array_equal(fields[key].to_numpy(), expected)
    else:
        raise ValueError(card)
    # Compile all paths once, then restore the exact initial state for timing.
    advance(0)
    ti.sync()
    st.upload_agents(a)
    st.upload_cells(eco)
    st.scalars.fill(0)
    st.counters.fill(0)
    _bins(st, a)
    if card == 'g2':
        engine.init_free_list()
    before_atoms = atoms(st, chem, eco.bio_cids)
    before_budget = energy_heat(st) + (_chemical_energy(st, chem, eco) if card == 'g3' else 0)
    durations = []
    for tick in range(1, 21):
        start = time.perf_counter()
        advance(tick)
        ti.sync()
        durations.append((time.perf_counter() - start) * 1000)
    after_atoms = atoms(st, chem, eco.bio_cids)
    alive = st.agents['alive'].to_numpy() != 0
    energies = st.agents['energy'].to_numpy()
    quantities = st.agents['inv_qty'].to_numpy()
    conf = st.agents['m_conf'].to_numpy()
    hops = st.agents['m_hops'].to_numpy()
    assert np.isfinite(energies).all() and (energies >= 0).all()
    assert np.isfinite(conf).all() and (conf >= 0).all() and (conf <= 1).all()
    assert (hops >= 0).all() and (hops <= 127).all()
    if card == 'g1':
        imported = float(st.scalars[2])
        np.testing.assert_allclose(after_atoms @ chem.elem_mass,
                                   before_atoms @ chem.elem_mass + imported, rtol=5e-4)
    else:
        np.testing.assert_allclose(after_atoms, before_atoms, rtol=2e-5, atol=1e-3)
        after_budget = energy_heat(st) + (_chemical_energy(st, chem, eco) if card == 'g3' else 0)
        np.testing.assert_allclose(after_budget, before_budget, rtol=5e-4, atol=1e-3)
    stats = dict(n_alive=int(alive.sum()), energy_sum=float(energies.sum(dtype=np.float64)),
                 inventory_qty=float(quantities.sum(dtype=np.float64)),
                 confidence_sum=float(conf.sum(dtype=np.float64)),
                 births=int(st.counters[1]), deaths=int(st.counters[2]),
                 trades=int(st.counters[4]), violent_deaths=int(st.counters[3]))
    if card == 'g2':
        assert stats['births'] > 0, 'birth path did no work'
    if card == 'g3':
        assert stats['inventory_qty'] < float(a['inv_qty'].sum()), 'consume path did no work'
    if card == 'g4':
        assert (st.agents['m_kind'].to_numpy() == K_PLACE).any(), 'observation path did no work'
    if card == 'g5':
        assert stats['violent_deaths'] > 0, 'combat death path did no work'
    record = dict(card=card, backend=backend, ticks=20, initial_alive=SMOKE_N,
                  ms_tick=float(np.mean(durations)), ms_tick_median=float(np.median(durations)),
                  before_atoms=before_atoms.tolist(), after_atoms=after_atoms.tolist(), stats=stats)
    if reference is not None:
        np.testing.assert_allclose(after_atoms, reference['after_atoms'], rtol=2e-5, atol=1e-3)
        for key, value in stats.items():
            # Cell scatter and conflict ordering can differ across backends.
            np.testing.assert_allclose(value, reference['stats'][key], rtol=max(.03, 6.0 / np.sqrt(max(1.0, abs(float(reference['stats'][key]))))),
                                       atol=10 if key.endswith('deaths') or key in ('births', 'trades') else 1)
        record['cpu_comparison_passed'] = True
    OUT.mkdir(exist_ok=True)
    result_path.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps(record), flush=True)
