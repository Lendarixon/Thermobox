"""Receipt provenance and evidence-window regressions."""
import pytest

from thermobox.metrics import ExchangeAudit


def test_same_tick_topup_preserves_old_resale_provenance():
    audit = ExchangeAudit()
    audit.trade((1, 0, 10, 20, 0, 4, 1, 2))
    audit.trade((2, 0, 11, 20, 0, 3, 2, 2))
    audit.trade((2, 0, 20, 30, 0, 6, 3, 1))
    row = audit.snapshot(2)
    assert row['marketable_good_cid'] == 0
    assert row['retraded_volume'] == 4  # Only the old receipt; new two churn.
    assert audit.receipts[(20, 0)][0] == 1
    audit.trade((3, 0, 20, 40, 0, 1, 4, 1))
    assert audit.snapshot(3)['retraded_volume_cumulative'] == 5


def test_quiet_window_does_not_erase_historical_good_or_claim_recent_trade():
    audit = ExchangeAudit()
    audit.trade((1, 0, 10, 20, 0, 4, 1, 2))
    audit.trade((2, 0, 20, 30, 0, 2, 2, 1))
    row = audit.snapshot(600)
    assert row['marketable_good_cid'] == 0
    assert row['most_traded_share'] == 1
    assert row['retraded_volume_cumulative'] == 2
    assert row['marketable_good_recent_cid'] == -1
    assert row['most_traded_recent_share'] == 0
    assert row['retraded_volume'] == 0
    assert row['marketable_good_windows'] == 1


def test_stability_uses_completed_active_buckets_not_snapshot_frequency():
    def replay(extra_snapshots):
        audit = ExchangeAudit()
        for tick, cid in ((1, 0), (260, 1), (520, 1)):
            audit.trade((tick, 0, 10, 20, cid, 4, 9, 1))
            audit.trade((tick + 1, 0, 20, 30, cid, 4, 8, 1))
            if extra_snapshots:
                audit.snapshot(tick + 2)
                audit.snapshot(tick + 3)
        return audit.snapshot(800)
    row = replay(False)
    assert row == replay(True)
    assert row['marketable_good_cid'] == 1
    assert row['most_traded_share'] == pytest.approx(2 / 3)
    assert row['marketable_good_stability'] == pytest.approx(2 / 3)
    assert row['marketable_good_windows'] == 3


def test_use_and_spoilage_debit_all_receipt_vintages():
    from thermobox.contracts import alloc_agents
    audit = ExchangeAudit()
    audit.trade((1, 0, 10, 20, 0, 4, 1, 1))
    audit.trade((2, 0, 11, 20, 0, 2, 2, 1))
    a = alloc_agents(1)
    a['alive'][0], a['id'][0] = True, 20
    a['inv_cid'][0, 0], a['inv_qty'][0, 0] = 0, 3
    audit.reconcile(a, [0.5, 1, 1])
    audit.discard(20, 0, 2.5)
    audit.trade((3, 0, 20, 30, 0, 1, 3, 1))
    assert audit.snapshot(3)['retraded_volume_cumulative'] == .5


def test_dissolved_minerals_fund_real_sunlit_synthesis_and_conserve_each_element():
    import numpy as np
    from thermobox.sim import Sim
    from thermobox.contracts import WorldConfig
    sim = Sim(WorldConfig(seed=3, width=1, height=1, n_agents=0, max_agents=1))
    eco = sim.eco
    eco.bio.fill(0)
    eco.regrowth_rate = eco.seed_rate = 0
    eco.mineral_contact = 1
    eco.reaction_stride = 1
    eco._biology = lambda: None

    def atoms():
        total = eco.stock[0].astype(float).copy()
        for cid, qty in zip(eco.waste_cid[0], eco.waste_qty[0]):
            if cid >= 0:
                total += np.bincount(sim.chem.graph(int(cid))[0], minlength=eco.n_elements) * qty
        return total

    before = atoms()
    initial_stock = float(eco.stock.sum())
    for tick in range(80):
        energy = sim._chemical_energy_local_ecology()
        eco.step(tick)
        assert sim._chemical_energy_local_ecology() - energy <= eco.sunlight + 1e-4
        np.testing.assert_allclose(atoms(), before, rtol=2e-6)
    assert np.any(eco.waste_cid >= eco.n_elements)
    assert eco.stock.sum() < initial_stock


def test_cached_thermodynamics_returns_independent_maps():
    from thermobox.chem import Chem
    chem = Chem(2, 10)
    cid = chem.intern((0, 0), ((0, 1, 1),))
    first = chem._reaction({0: 2}, [cid], (0,))
    first.consumes[0] = 99
    first.produces[cid] = 99
    other = chem._reaction({0: 2}, [cid], (1,))
    assert other.consumes == {0: 2}
    assert other.produces == {cid: 1}
    assert other.catalysts == (1,)
    assert other.dG == chem.formation_energy(cid)


def test_compiled_market_aggregation_matches_numpy_with_nonfinite_beliefs():
    import numpy as np
    from thermobox.market import _base_value_kernel
    from thermobox.contracts import PROP_DIM
    rng = np.random.default_rng(734)
    for elemental in (False, True):
        for _ in range(50):
            props = rng.normal(0, 2, PROP_DIM)
            props[rng.integers(PROP_DIM)] = rng.choice([np.nan, np.inf, -np.inf])
            energy, sat = rng.uniform(0, 100), rng.uniform(0, 100)
            p = np.maximum(np.nan_to_num(props, nan=0., posinf=0., neginf=0.), 0)
            value = (.1 + p[0] * (1 + 10 / (1 + energy)) + p[2] + .3*p[4]
                     + .2*p[5] + .2*p[8] + .2*p[9]) / (1 + p[1])
            if elemental:
                value /= 1 + sat
            assert _base_value_kernel(props, energy, sat, elemental) == value


def test_unsaturated_addition_conserves_atoms_and_opens_saturated_feedstock():
    import numpy as np
    from thermobox.chem import Chem
    chem = Chem(1, 10, max_atoms=None)
    elem = int(np.flatnonzero(chem.elem_valence >= 2)[0])
    order = int(chem.elem_valence[elem])
    # The chemistry represents bond orders up to three.
    if order == 4:
        elem = int(np.flatnonzero((chem.elem_valence >= 2) & (chem.elem_valence <= 3))[0])
        order = int(chem.elem_valence[elem])
    cid = chem.intern((elem, elem), ((0, 1, order),))
    reactions = chem.candidate_reactions([cid], np.random.default_rng(12))
    joins = [r for r in reactions if any(len(chem.graph(c)[0]) == 4 for c in r.produces)]
    assert joins  # Old free-valence-only rule could never join this feedstock.
    rxn = joins[0]
    delta = sum(chem.exergy_value(c) * q for c, q in rxn.produces.items()) - 2 * chem.exergy_value(cid)
    paid = max(rxn.barrier, rxn.dG, delta, 0)
    result = chem.react({cid: 2}, rxn, paid)
    assert result.ok
    assert sum(chem.mass(c) * q for c, q in result.consumed.items()) == sum(
        chem.mass(c) * q for c, q in result.produced.items())
    assert paid - delta >= 0  # Exergy adapter cannot hide a free energy source.


def test_receipt_death_index_handles_losses_and_old_checkpoint_migration():
    audit = ExchangeAudit()
    audit.trade((1, 0, 10, 20, 0, 4, 1, 1))
    audit.trade((2, 0, 11, 20, 2, 2, 3, 1))
    audit.discard(20, 0, 4)
    assert audit.agent_goods[20] == {2}
    del audit.agent_goods
    del audit.receipt_lots
    audit.death(20)
    assert all(agent != 20 for agent, _ in audit.receipts)
    audit.trade((3, 0, 20, 30, 2, 5, 4, 1))
    assert audit.snapshot(3)['retraded_volume_cumulative'] == 0


def test_low_yield_ecology_replaces_generations_below_the_safety_cap():
    from thermobox.sim import Sim
    from thermobox.contracts import WorldConfig
    sim = Sim(WorldConfig(seed=3, width=8, height=8, n_agents=28, max_agents=256))
    generations = {int(i): 0 for i in sim.a['id'][sim.a['alive']]}
    maximum = 0
    cap_ticks = 0
    for _ in range(1600):
        sim.step()
        for event in sim.events[-20:]:
            if event['type'] == 'birth' and event['agent'] not in generations:
                generation = generations[event['detail']['parent']] + 1
                generations[event['agent']] = generation
                maximum = max(maximum, generation)
        cap_ticks += int(sim.a['alive'].sum() == sim.cfg.max_agents)
    assert sim.a['alive'].sum() >= 20
    assert maximum >= 3
    assert sim.births > 28 and sim.deaths > 28
    assert cap_ticks == 0
    assert abs(sim.ledger()['mass_drift']) < 1e-3
