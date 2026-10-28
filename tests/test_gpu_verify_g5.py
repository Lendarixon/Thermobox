import numpy as np
import pytest
from gpu import layout, k_social
from gpu.verify_support import world, atoms, energy_heat
from thermobox.contracts import A_SEIZE, A_STORE


@pytest.mark.parametrize('seed', [1, 13, 991])
def test_conflicting_compound_spoilage_preserves_elements(seed):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=257, seed=seed, width=1, height=1)
    # More compound identities than the four waste slots. All writers collide.
    for e in range(5):
        chem.intern((e, e), ((0, 1, 1),))
    a['inv_cid'][:, 0] = 8 + np.arange(257) % (chem.n_compounds - 8)
    a['inv_qty'][:, 0] = np.linspace(.125, 9, 257)
    st.upload_agents(a)
    engine = k_social.build(st, cfg, chem=chem)
    before = atoms(st, chem, eco.bio_cids)
    for _ in range(5):
        engine.spoil(dt=2)
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before, rtol=2e-5, atol=2e-5)
    assert st.agents['inv_qty'].to_numpy()[:, 0].sum() < a['inv_qty'][:, 0].sum()


@pytest.mark.parametrize('seed', [1, 13, 991])
def test_mutually_attacking_population_conserves_energy_and_drops(seed):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=65, seed=seed, width=1, height=1)
    a['last_action'][:] = A_SEIZE
    a['health'][:] = .00001  # Every resolved pair must take the death path.
    a['inv_cid'][:, 0] = np.arange(65) % chem.n_compounds
    a['inv_qty'][:, 0] = 3
    st.upload_agents(a)
    engine = k_social.build(st, cfg, chem=chem)
    before, budget = atoms(st, chem, eco.bio_cids), energy_heat(st)
    engine.seize(tick=1)
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before, rtol=2e-5, atol=2e-5)
    assert energy_heat(st) == pytest.approx(budget, rel=2e-5)
    alive = st.agents['alive'].to_numpy() != 0
    assert (~alive).sum() > 0
    assert st.counters[2] == (~alive).sum()
    assert st.counters[3] == (~alive).sum()
    assert np.all(st.agents['energy'].to_numpy()[~alive] == 0)


def test_spoil_rejects_bad_dt_without_modifying_state():
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=1)
    engine = k_social.build(st, cfg, chem=chem)
    for dt in (-1, np.nan, np.inf):
        with pytest.raises(ValueError):
            engine.spoil(dt=dt)
    np.testing.assert_array_equal(st.agents['energy'].to_numpy(), a['energy'])
