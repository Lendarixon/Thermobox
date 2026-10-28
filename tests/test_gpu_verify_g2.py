import numpy as np
import pytest
from gpu import layout, k_life
from gpu.verify_support import world, atoms, energy_heat
from thermobox.contracts import G_FECUND, K_PLACE


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_conflicting_death_drops_preserve_every_element(seed):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=257, seed=seed, width=1, height=1)
    a['energy'][:] = 5
    a['health'][:] = 0
    a['inv_cid'][:, 0] = np.arange(257) % chem.n_compounds
    a['inv_qty'][:, 0] = np.linspace(.1, 4, 257)
    st.upload_agents(a)
    engine = k_life.build(st, cfg, chem=chem)
    before, energy = atoms(st, chem, eco.bio_cids), energy_heat(st)
    engine.metabolism(1)
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before, rtol=2e-5, atol=2e-5)
    assert not st.agents['alive'].to_numpy().any()
    free = engine.free_list.to_numpy()[:engine.free_count()]
    assert len(free) == 257 and len(np.unique(free)) == 257
    assert energy_heat(st) == pytest.approx(energy, rel=2e-5)


@pytest.mark.parametrize('seed', [1, 13, 991])
def test_birth_reuse_ids_free_partition_and_exact_inheritance_count(seed):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=129, alive=64, seed=seed, width=1, height=1)
    a['id'][64:] += 10000  # Inactive slots still establish the monotonic ID floor.
    old_max = int(a['id'].max())
    a['genome'][:, G_FECUND] = 255
    a['age_ticks'][:64] = 100
    a['m_kind'][:64] = K_PLACE
    a['m_conf'][:64] = 1
    st.upload_agents(a)
    engine = k_life.build(st, cfg, chem=chem)
    budget = energy_heat(st)
    for tick in range(1, 81):
        engine.births(tick)
        live = st.agents['alive'].to_numpy() != 0
        free = engine.free_list.to_numpy()[:engine.free_count()]
        np.testing.assert_array_equal(np.sort(free), np.flatnonzero(~live))
        assert len(np.unique(free)) == len(free)
        assert energy_heat(st) == pytest.approx(budget, rel=2e-5)
    children = np.flatnonzero(st.agents['parent'].to_numpy() >= 0)
    assert len(children) > 0
    ids = st.agents['id'].to_numpy()
    assert np.all(ids[children] > old_max)
    assert len(np.unique(ids[live])) == live.sum()
    inherited = (st.agents['m_conf'].to_numpy()[children] > 0).sum(axis=1)
    assert np.isin(inherited, [9, 10]).all()
