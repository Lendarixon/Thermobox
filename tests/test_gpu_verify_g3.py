import numpy as np
import pytest
import taichi as ti
from gpu import layout, k_decide
from gpu.verify_support import world, atoms
from thermobox.contracts import A_CONSUME, A_REST, K_TRUST, MEM_WAYS, MEM_SETS


def test_signed_subject_hash_matches_cpu():
    layout.init('cpu')
    subjects = np.array([-2147483648, -2, -1, 0, 1, 2147483647], np.int32)
    source = ti.field(ti.i32, shape=len(subjects))
    out = ti.field(ti.i32, shape=len(subjects))
    source.from_numpy(subjects)

    @ti.kernel
    def check():
        for i in range(len(subjects)):
            out[i] = k_decide.slot_start(source[i], K_TRUST)
    check()
    expected = [hash((int(s), K_TRUST)) % MEM_SETS * MEM_WAYS for s in subjects]
    np.testing.assert_array_equal(out.to_numpy(), expected)


def test_cadence_does_not_overflow_at_large_ids():
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=4)
    cfg.decide_period = 3
    a['id'][:] = [2147483644, 2147483645, 2147483646, 2147483647]
    a['health'][:] = .5
    a['last_action'][:] = A_REST
    st.upload_agents(a)
    engine = k_decide.build(st, cfg, chem=chem, eco=eco)
    engine.resolve(100)
    expected = ((a['id'] + 100) % 3) == 0
    np.testing.assert_allclose(st.agents['health'].to_numpy(), .5 + .003 * expected, atol=1e-6)


def test_small_consumption_at_large_energy_accounts_for_storage_rounding():
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=1, width=1, height=1)
    cid = int(eco.bio_cids[0])
    a['id'][:] = 0
    a['energy'][:] = 1e8
    a['last_action'][:] = A_CONSUME
    a['inv_cid'][0, 0] = cid
    a['inv_qty'][0, 0] = 1e-4
    st.upload_agents(a)
    engine = k_decide.build(st, cfg, chem=chem, eco=eco)
    engine.intent_target_id[0] = cid
    engine.intent_qty[0] = 1e-4
    before = atoms(st, chem, eco.bio_cids)
    engine.resolve(0)
    assert st.agents['inv_qty'][0, 0] == 0
    assert float(st.agents['energy'][0]) - 1e8 + float(st.scalars[0]) == pytest.approx(
        chem.exergy_value(cid) * float(a['inv_qty'][0, 0]), rel=1e-5, abs=1e-8)
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before, rtol=1e-6, atol=1e-5)


def test_action_frequencies_against_actual_cpu_choose():
    # Call the real reference; the original utility test hand-copies its math.
    from thermobox.sim import Sim
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=2048, width=64, height=64, seed=13)
    sim = Sim(cfg)
    sim.a = a
    sim.chem = chem
    sim.eco = eco
    sim.food_cid = int(eco.bio_cids[0])
    cfg.decide_period = 1
    a['energy'][:] = np.resize(np.array([50, 78, 100], np.float32), 2048)
    a['inv_cid'][:, 0] = sim.food_cid
    a['inv_qty'][:, 0] = .25
    a['l2_b'][:, 0] = 2
    st.upload_agents(a)
    engine = k_decide.build(st, cfg, chem=chem, eco=eco)
    reference = sim._choose(np.arange(2048))
    expected = np.bincount([entry['act'] for entry in reference.values()], minlength=15) / 2048
    engine.decide(0)
    actual = np.bincount(st.agents['last_action'].to_numpy(), minlength=15) / 2048
    assert np.count_nonzero(expected) >= 3
    assert .5 * np.abs(actual - expected).sum() < .09
