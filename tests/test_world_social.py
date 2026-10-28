"""Tests for thermobox/world_social.py: SocialLayer.

Verifies:
- Integration with a real Sim(WorldConfig(n_agents=200, width=24, height=24, max_agents=800), flags False)
- Initial sex ratio within 0.3-0.7
- choose_mate never returns same-sex and avoids close kin relative to baseline
- on_birth sex chromosome inheritance achieves ~1:1 Mendelian ratio over many births
- Energy conservation in on_birth asymmetry transfers
- State roundtrip (state_dict / load_state_dict)
- Hooks aligned shapes for all agent hooks
- Metrics dictionary containing all soc_* keys
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

cur_root = Path(__file__).resolve().parent.parent
if str(cur_root) not in sys.path:
    sys.path.insert(0, str(cur_root))

desktop_thermobox = Path(r"C:\Users\ninja\Desktop\Thermobox")
if desktop_thermobox.exists() and str(desktop_thermobox) not in sys.path:
    sys.path.append(str(desktop_thermobox))

import thermobox

local_tb = cur_root / "thermobox"
if local_tb.exists() and str(local_tb) not in thermobox.__path__:
    thermobox.__path__.insert(0, str(local_tb))

import numpy as np
import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_social import SocialLayer
from thermobox import sexgen


def make_sim() -> Sim:
    """Create real Sim instance with specified WorldConfig and flags False."""
    cfg = WorldConfig(
        seed=42,
        width=24,
        height=24,
        n_agents=200,
        max_agents=800,
        geography=False,
        modifiers=False,
        matter_effects=False,
        info_channels=False,
        sexes=False,
        discovery_metrics=False,
    )
    return Sim(cfg)


def test_init_and_sex_ratio():
    """Verify on_init yields initial sex ratio in [0.3, 0.7]."""
    sim = make_sim()
    layer = SocialLayer(sim)
    layer.on_init()

    alive = sim.a["alive"]
    assert int(np.sum(alive)) == 200

    frac = sexgen.male_fraction(layer.sex_chr, alive)
    assert 0.3 <= frac <= 0.7, f"Expected male fraction in [0.3, 0.7], got {frac}"

    ratio = sexgen.sex_ratio(layer.sex_chr, alive)
    # 0.3/0.7 ~ 0.43 to 0.7/0.3 ~ 2.33
    assert 0.3 <= ratio <= 3.0, f"Expected sex ratio around 1.0, got {ratio}"

    # Expression should be around 1.0
    alive_expr = layer.expr[alive]
    assert np.all(alive_expr >= sexgen.EXPR_MIN)
    assert np.all(alive_expr <= sexgen.EXPR_MAX)
    assert abs(float(np.mean(alive_expr)) - 1.0) < 0.1


def test_choose_mate_never_returns_same_sex():
    """Verify choose_mate strictly rejects same-sex candidates."""
    sim = make_sim()
    layer = SocialLayer(sim)
    layer.on_init()

    chooser = 0
    sim.a["energy"][chooser] = 50.0
    c_sex = sexgen.determine_sex(layer.sex_chr[chooser])

    # Find or set candidates that have the identical sex as chooser
    same_sex_cands = [
        c for c in range(1, 10)
        if sexgen.determine_sex(layer.sex_chr[c]) == c_sex
    ]
    assert len(same_sex_cands) > 0

    choice = layer.choose_mate(chooser, same_sex_cands)
    assert choice == -1, f"Expected -1 when all candidates are same-sex, got {choice}"

    # Mix of same-sex and opposite-sex
    opp_sex_cands = [
        c for c in range(1, 20)
        if sexgen.determine_sex(layer.sex_chr[c]) != c_sex
    ]
    assert len(opp_sex_cands) > 0

    mixed = same_sex_cands + opp_sex_cands
    choice_mixed = layer.choose_mate(chooser, mixed)
    if choice_mixed != -1:
        chosen_sex = sexgen.determine_sex(layer.sex_chr[choice_mixed])
        assert chosen_sex != c_sex, f"Chooser sex {c_sex} matched chosen mate sex {chosen_sex}"


def test_choose_mate_kin_avoidance_relative_to_baseline():
    """Verify kin avoidance penalty reduces choice of close kin compared to unrelated baseline."""
    sim = make_sim()
    layer = SocialLayer(sim)
    layer.on_init()

    chooser = 0
    layer.sex_chr[chooser] = [0, 0]  # Female
    sim.a["energy"][chooser] = 60.0

    cand_unrelated = 1
    cand_kin = 2

    layer.sex_chr[cand_unrelated] = [0, 1]  # Male
    layer.sex_chr[cand_kin] = [0, 1]        # Male

    # Make cand_kin a close relative (child of chooser)
    sim.a["parent"][cand_kin] = sim.a["id"][chooser]
    sim.a["parent"][cand_unrelated] = -1

    # Equalize traits between candidates
    for c in (cand_unrelated, cand_kin):
        sim.a["energy"][c] = 50.0
        sim.a["health"][c] = 1.0
        sim.a["genome"][c] = sim.a["genome"][chooser]
        layer.expr[c] = layer.expr[chooser]
        layer.competence[c] = 0.5
        sim.a["x"][c] = sim.a["x"][chooser]
        sim.a["y"][c] = sim.a["y"][chooser]

    unrelated_count = 0
    kin_count = 0
    n_trials = 300

    for _ in range(n_trials):
        sim.a["energy"][chooser] = 60.0
        choice = layer.choose_mate(chooser, [cand_unrelated, cand_kin])
        assert choice in (cand_unrelated, cand_kin)
        if choice == cand_unrelated:
            unrelated_count += 1
        elif choice == cand_kin:
            kin_count += 1

    # Unrelated candidate chosen significantly more frequently than close kin
    assert unrelated_count > kin_count
    assert unrelated_count > n_trials * 0.55


def test_birth_inheritance_sex_ratio_1_to_1():
    """Verify Mendelian segregation produces ~1:1 sex ratio over many births."""
    sim = make_sim()
    layer = SocialLayer(sim)
    layer.on_init()

    mother = 0
    father = 1
    child = 200

    layer.sex_chr[mother] = [0, 0]  # Female
    layer.sex_chr[father] = [0, 1]  # Male

    males = 0
    females = 0
    n_births = 1000

    for _ in range(n_births):
        sim.a["energy"][mother] = 80.0
        sim.a["energy"][child] = 24.0
        layer.on_birth(child, mother, father)
        c_sex = sexgen.determine_sex(layer.sex_chr[child])
        if c_sex == sexgen.SEX_MALE:
            males += 1
        else:
            females += 1

    ratio = males / females
    frac = males / (males + females)
    assert 0.85 <= ratio <= 1.18, f"Expected ratio ~1.0, got {ratio}"
    assert 0.45 <= frac <= 0.55, f"Expected male fraction ~0.5, got {frac}"


def test_energy_conserved_in_on_birth_transfers():
    """Verify maternal endowment asymmetry is strictly transferred without creating energy."""
    sim = make_sim()
    layer = SocialLayer(sim)
    layer.on_init()

    mother = 0
    father = 1
    child = 200

    layer.sex_chr[mother] = [0, 0]
    layer.sex_chr[father] = [0, 1]

    sim.a["energy"][mother] = 100.0
    sim.a["energy"][child] = 24.0
    tot_before = float(sim.a["energy"].sum())

    mother_e_before = float(sim.a["energy"][mother])
    child_e_before = float(sim.a["energy"][child])

    layer.on_birth(child, mother, father)

    tot_after = float(sim.a["energy"].sum())
    np.testing.assert_allclose(tot_before, tot_after, atol=1e-5)

    mother_e_after = float(sim.a["energy"][mother])
    child_e_after = float(sim.a["energy"][child])

    # Mother transferred extra endowment to child
    assert mother_e_after < mother_e_before
    assert child_e_after > child_e_before
    np.testing.assert_allclose(
        mother_e_before - mother_e_after,
        child_e_after - child_e_before,
        atol=1e-5,
    )


def test_state_roundtrip():
    """Verify state_dict and load_state_dict preserve arrays exactly."""
    sim = make_sim()
    layer = SocialLayer(sim)
    layer.on_init()

    state = layer.state_dict()
    assert "sex_chr" in state
    assert "expr" in state
    assert "competence" in state

    # Mutate layer state
    layer.sex_chr[:] = 99
    layer.expr[:] = 0.5
    layer.competence[:] = 0.1

    layer.load_state_dict(state)
    np.testing.assert_array_equal(layer.sex_chr, state["sex_chr"])
    np.testing.assert_allclose(layer.expr, state["expr"])
    np.testing.assert_allclose(layer.competence, state["competence"])


def test_hooks_aligned_shapes_and_metrics():
    """Verify all layer hooks return aligned arrays with matching shapes and valid metrics."""
    sim = make_sim()
    layer = SocialLayer(sim)
    layer.on_init()

    idx = np.array([0, 1, 10, 42, 99], dtype=int)
    for trait in ["strength", "risk", "fecund", "metab", "speed", "assim"]:
        tm = layer.trait_multiplier(trait, idx)
        assert tm.shape == idx.shape, f"Trait multiplier shape mismatch for {trait}"
        assert tm.dtype == np.float32
        assert np.all(tm > 0.0)

    # Standard layer protocol hooks
    passable = layer.passable(np.array([1, 2]), np.array([3, 4]))
    assert passable.shape == (2,)

    mc = layer.move_cost_multiplier(idx, 0, 0, 1, 1, 0.0)
    assert mc.shape == idx.shape

    ls = layer.lifespan_multiplier(idx)
    assert ls.shape == idx.shape

    hm = layer.harvest_multiplier(idx)
    assert hm.shape == idx.shape

    sm = layer.spoilage_multiplier(idx)
    assert sm.shape == idx.shape

    assert layer.mass_total() == 0.0
    assert layer.exchange_phase() is False

    # Metrics
    m = layer.metrics()
    required_keys = [
        "soc_sex_ratio",
        "soc_mate_assortment",
        "soc_expression_divergence",
        "soc_deviator_share",
        "soc_competence_mean",
    ]
    for k in required_keys:
        assert k in m, f"Missing metric key {k}"
        assert isinstance(m[k], float)
        assert np.isfinite(m[k])


def test_lifecycle_step_integration():
    """Verify before_step and after_step run cleanly in tick cycle."""
    sim = make_sim()
    layer = SocialLayer(sim)
    layer.on_init()

    layer.before_step()
    sim.step()
    layer.after_step()

    m = layer.metrics()
    assert 0.0 <= m["soc_competence_mean"] <= 1.0
