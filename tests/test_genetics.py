"""Acceptance tests for genes, genetic operators, and conservative births."""
import numpy as np
import pytest

from thermobox.contracts import *
from thermobox import genetics as gen, inventory as inv, knowledge as know
from thermobox.chem import Chem


def parents():
    a = alloc_agents(4)
    a["alive"][:2] = True
    a["id"][:] = [10, 20, 30, 40]
    a["health"][:2] = 1
    a["energy"][:2] = [100, 70]
    a["genome"][0] = 85
    a["genome"][1] = 170
    a["l2_w"][0], a["l2_w"][1] = 2, 6
    a["l2_b"][0], a["l2_b"][1] = 4, 8
    return a


def test_gene_and_all_trait_ranges():
    expected = [(0.5, 1.5), (1, 5), (0.4, 1), (0.2, 2),
                (0.80, 0.99), (0, 1), (0, 1), (0, 1),
                (0.5, 2), (0.5, 2), (0.7, 1.3), (1, 3),
                (0, 1), (4, 20), (0, 1), (0.6, 1.6)]
    a = alloc_agents(256)
    a["genome"][:] = np.arange(256, dtype=np.uint8)[:, None]
    for g, (lo, hi) in enumerate(expected):
        assert gen.gene(a, 0, g) == 0
        assert gen.gene(a, 255, g) == 1
        assert gen.trait(a["genome"][0], g) == pytest.approx(lo)
        assert gen.trait(a["genome"][-1], g) == pytest.approx(hi)
        values = [gen.trait(row, g) for row in a["genome"]]
        assert np.all(np.diff(values) >= 0)
        if g == G_PERCEPT:
            assert all(isinstance(v, int) for v in values)


def test_cost_is_convex_in_every_gene_and_capabilities_are_costlier():
    for g in range(N_GENES):
        rows = np.zeros((256, N_GENES), dtype=np.uint8)
        rows[:, g] = np.arange(256)
        costs = gen.gene_cost(rows)
        assert costs.dtype == np.float32 and costs.shape == (256,)
        assert costs[0] == 0 and np.all(np.diff(costs) > 0)
        assert np.all(np.diff(costs.astype(np.float64), n=2) > 0)
    solo = np.eye(N_GENES, dtype=np.uint8) * 255
    costs = gen.gene_cost(solo)
    assert min(costs[[G_ASSIM, G_LEARN, G_STRENGTH, G_SPEED]]) > max(
        costs[[G_RISK, G_TRUST, G_AGGR]])
    assert gen.gene_cost(np.empty((0, N_GENES), np.uint8)).shape == (0,)
    uniform = np.broadcast_to(np.arange(256, dtype=np.uint8)[:, None], (256, N_GENES))
    assert gen.gene_cost(uniform).mean() == pytest.approx(0.08, rel=1e-6)


def test_max_all_is_nonviable_in_bounded_food_fitness_model():
    rows = np.array([[128]*N_GENES, [255]*N_GENES], dtype=np.uint8)
    costs = gen.gene_cost(rows)
    assert costs[0] == pytest.approx(0.05, rel=0.02)
    # Intake saturates at 1.4; other capabilities bring no extra food here.
    intake = np.array([min(1.4, 1.25 * gen.trait(row, G_ASSIM)) for row in rows])
    metabolism = np.array([gen.trait(row, G_METAB) for row in rows])
    fitness = intake - WorldConfig().base_metab * metabolism - costs
    assert fitness[0] > 0 > fitness[1]


def test_crossover_is_uniform_within_bytes_and_preserves_parents():
    rng = np.random.default_rng(7)
    left = np.full(N_GENES, 85, np.uint8)
    right = np.full(N_GENES, 170, np.uint8)
    children = np.array([gen.crossover(left, right, rng) for _ in range(1500)])
    assert np.any((children != 85) & (children != 170))
    bits = np.unpackbits(children[:, :, None], axis=2)
    np.testing.assert_allclose(bits.mean(axis=(0, 1)), 0.5, atol=0.012)
    np.testing.assert_array_equal(left, 85)
    np.testing.assert_array_equal(right, 170)
    # A bit common to both parents cannot be changed by crossover.
    same = gen.crossover(left, left, rng)
    np.testing.assert_array_equal(same, left)
    np.testing.assert_array_equal(gen.crossover(left, right, np.random.default_rng(4)),
                                  gen.crossover(left, right, np.random.default_rng(4)))


def test_mutation_endpoints_rate_determinism_and_no_aliasing():
    row = np.arange(N_GENES, dtype=np.uint8)
    original = row.copy()
    unchanged = gen.mutate(row, np.random.default_rng(3), p=0)
    np.testing.assert_array_equal(unchanged, row)
    assert not np.shares_memory(unchanged, row)
    np.testing.assert_array_equal(gen.mutate(row, np.random.default_rng(3), p=1),
                                  np.bitwise_not(row))
    rng = np.random.default_rng(41)
    zero = np.zeros(N_GENES, np.uint8)
    samples = np.array([gen.mutate(zero, rng) for _ in range(3000)])
    assert np.unpackbits(samples).mean() == pytest.approx(0.004, abs=0.0004)
    np.testing.assert_array_equal(gen.mutate(row, np.random.default_rng(9)),
                                  gen.mutate(row, np.random.default_rng(9)))
    np.testing.assert_array_equal(row, original)


@pytest.mark.parametrize("p", [-0.1, 1.1, np.nan, np.inf])
def test_invalid_mutation_probability(p):
    with pytest.raises(ValueError):
        gen.mutate(np.zeros(N_GENES, np.uint8), np.random.default_rng(1), p)


@pytest.mark.parametrize("partner", [None, 1])
@pytest.mark.parametrize("base", [0.5, 1.0, 2.5])
def test_birth_conserves_energy_inventory_and_initializes_child(partner, base):
    a, chem = parents(), Chem(12, 8)
    cfg = WorldConfig(width=3, height=2, base_metab=base)
    cid = chem.intern((0, 1), ((0, 1, 1),))
    inv.add(a, 0, cid, 2.5)
    inv.add(a, 1, 2, 3)
    mass_before = sum(chem.mass(c)*q for i in range(4) for c, q in inv.contents(a, i).items())
    before = {k: v.copy() for k, v in a.items()}
    energy_before = a["energy"].astype(np.float64).sum()
    # A recycled slot has stale nonphysical state which must be reset.
    for key in ("is_player", "sat", "kills", "age_ticks", "l2_w", "m_kind", "m_conf"):
        a[key][2] = 1
    assert gen.reproduce(a, 0, partner, 2, np.random.default_rng(8), 50, cfg)
    assert a["energy"].astype(np.float64).sum() == pytest.approx(
        energy_before - gen.BIRTH_COST * base)
    assert a["energy"][2] == pytest.approx(gen.CHILD_ENDOWMENT * base)
    assert a["alive"][2] and a["health"][2] == 1 and a["id"][2] == 41
    assert a["parent"][2] == 10 and a["born"][2] == 50
    assert a["age_ticks"][2] == a["kills"][2] == 0
    assert not a["is_player"][2] and not a["sat"][2].any()
    assert a["attacked_by"][2] == -1 and not a["m_conf"][2].any()
    assert not a["m_kind"][2].any() and np.all(a["m_src"][2] == -1)
    assert np.all(a["inv_cid"][2] == -1) and not a["inv_qty"][2].any()
    assert int(a["x"][2]) + int(a["y"][2]) <= 1
    assert 0 <= a["x"][2] < cfg.width and 0 <= a["y"][2] < cfg.height
    expected_w, expected_b = (1, 2) if partner is None else (2, 3)
    np.testing.assert_array_equal(a["l2_w"][2], expected_w)
    np.testing.assert_array_equal(a["l2_b"][2], expected_b)
    for key in a:
        np.testing.assert_array_equal(a[key][1], before[key][1])
        np.testing.assert_array_equal(a[key][3], before[key][3])
        if key != "energy":
            np.testing.assert_array_equal(a[key][0], before[key][0])
    mass_after = sum(chem.mass(c)*q for i in range(4) for c, q in inv.contents(a, i).items())
    assert mass_after == mass_before


def test_knowledge_inheritance_retains_cache_semantics_and_lazy_age():
    a, chem = parents(), Chem(4, 8)
    for subj in range(8):
        for prop in range(MEM_WAYS):
            know.mem_write(a, 0, K_PROP, subj, [prop, chem.properties(subj)[prop], 0],
                           0.9, 2, hops=126 if prop == 0 else 127)
    occupied = np.flatnonzero(a["m_kind"][0] != K_EMPTY)
    assert len(occupied) > 10
    assert gen.reproduce(a, 0, 1, 2, np.random.default_rng(70), 100, WorldConfig())
    inherited = np.flatnonzero(a["m_kind"][2] != K_EMPTY)
    assert abs(len(inherited) - 0.3 * len(occupied)) < 1
    for slot in inherited:
        for key in ("m_kind", "m_subj", "m_val", "m_stamp"):
            np.testing.assert_array_equal(a[key][2, slot], a[key][0, slot])
        assert a["m_conf"][2, slot] == pytest.approx(a["m_conf"][0, slot] * 0.6)
        assert a["m_hops"][2, slot] == 127 and a["m_src"][2, slot] == 10
        found, _, confidence = know.mem_read(a, 2, K_PROP, int(a["m_subj"][2, slot]), 100)
        assert found and confidence == pytest.approx(0.54 * np.exp(-0.002 * 98))
    assert know.belief_accuracy(a, np.array([2]), chem, 100) == pytest.approx(1)
    a["m_val"][2, inherited] = -9
    assert np.all(a["m_val"][0, occupied, 0] >= 0)


@pytest.mark.parametrize("failure", ["poor", "threshold", "dead", "dead_partner", "occupied",
                                    "energy", "inventory", "same", "self_mate", "index",
                                    "outside"])
def test_refused_birth_changes_neither_state_nor_rng(failure):
    a, cfg = parents(), WorldConfig()
    i, j, child = 0, 1, 2
    if failure == "poor": a["energy"][0] = 1
    if failure == "threshold":
        a["genome"][0, G_FECUND] = 255
        a["energy"][0] = 14.5
    if failure == "dead": a["alive"][0] = False
    if failure == "dead_partner": a["alive"][1] = False
    if failure == "occupied": a["alive"][2] = True
    if failure == "energy": a["energy"][2] = 0.1
    if failure == "inventory": inv.add(a, 2, 0, 1)
    if failure == "same": child = 0
    if failure == "self_mate": j = 0
    if failure == "index": child = -1
    if failure == "outside": a["x"][0] = -1
    before = {k: v.copy() for k, v in a.items()}
    rng, control = np.random.default_rng(42), np.random.default_rng(42)
    assert not gen.reproduce(a, i, j, child, rng, 5, cfg)
    for key in a:
        np.testing.assert_array_equal(a[key], before[key])
    np.testing.assert_array_equal(rng.random(10), control.random(10))


def test_birth_determinism_independent_of_global_rng_and_asexual_extra_mutation():
    a, b = parents(), parents()
    global_before = np.random.get_state()
    assert gen.reproduce(a, 0, 1, 2, np.random.default_rng(5), 7, WorldConfig())
    assert gen.reproduce(b, 0, 1, 2, np.random.default_rng(5), 7, WorldConfig())
    for key in a:
        np.testing.assert_array_equal(a[key], b[key])
    sexual_rng = np.random.default_rng(5)
    expected_sexual = gen.mutate(gen.crossover(a["genome"][0], a["genome"][1], sexual_rng),
                                 sexual_rng)
    np.testing.assert_array_equal(a["genome"][2], expected_sexual)
    global_after = np.random.get_state()
    for old, new in zip(global_before, global_after):
        np.testing.assert_equal(old, new)
    a = parents()
    original = a["genome"][0].copy()
    expected = gen.mutate(original, np.random.default_rng(9), p=0.008)
    assert gen.reproduce(a, 0, None, 2, np.random.default_rng(9), 8, WorldConfig())
    np.testing.assert_array_equal(a["genome"][2], expected)


def test_lifespan_and_soft_hazard():
    cfg = WorldConfig(ticks_per_day=24)
    low, high = np.zeros(N_GENES, np.uint8), np.full(N_GENES, 255, np.uint8)
    assert gen.lifespan_ticks(low, cfg) == pytest.approx(720)
    assert gen.lifespan_ticks(high, cfg) == pytest.approx(1920)
    life = gen.lifespan_ticks(low, cfg)
    risks = [gen.age_hazard(low, t, cfg) for t in (0, life/2, life, 2*life)]
    assert 0 <= risks[0] < risks[1] < risks[2] < risks[3] < 1
    assert gen.age_hazard(high, life, cfg) < risks[2]
    assert gen.age_hazard(low, 1e30, cfg) == 1
    # The supplied probabilities reproduce the stated survival curve.
    survival = np.prod([1-gen.age_hazard(low, t, cfg) for t in range(int(life))])
    assert survival == pytest.approx(np.exp(-1), rel=1e-10)


def test_diversity_empty_single_clone_endpoint_and_alive_selection():
    a = alloc_agents(4)
    a["genome"][1] = 255
    assert gen.gene_diversity(a, np.array([], dtype=int)) == 0
    assert gen.gene_diversity(a, [0]) == 0
    assert gen.gene_diversity(a, [0, 2, 3]) == 0
    assert gen.gene_diversity(a, [0, 1]) == 1
    assert gen.gene_diversity(a, np.array([True, True, False, False])) == 1
