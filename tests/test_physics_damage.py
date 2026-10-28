"""Tests for thermobox/physics/damage.py (Card B: damage accumulation, ageing, health).

Tests:
- Baseline ageing happens even in ideal conditions (lifespan finite).
- Thermal stress shortens lifespan.
- Better repair_eff lengthens lifespan but costs energy.
- Repair cost > 0.
- Monotonic behaviours (damage, hazard, integrity, health, thermal stress, toxins).
- Determinism with seeded rng for stochastic death draw.
- Batch and row-indexing updates, energy/heat consistency, irreversibility.
"""
import numpy as np
import pytest

from thermobox.physics import damage


def test_baseline_ageing_finite_lifespan():
    """Baseline ageing happens even in ideal conditions, resulting in finite lifespan."""
    dt = 1.0
    t_opt = 1.0
    t_width = 0.5
    t_body = t_opt  # Ideal temperature
    toxic_load = 0.0  # No toxins
    metabolic_rate = 1.0
    repair_eff = 0.5  # Standard repair

    d = np.array([0.0], dtype=np.float32)
    damages = []
    death_probs = []

    # Simulate steps
    max_steps = 3000
    cum_survival = 1.0
    died_step = None
    rng = np.random.default_rng(seed=42)

    for step in range(max_steps):
        res = damage.accumulate(
            d, rows=None, dt=dt,
            T_body=t_body, T_opt=t_opt, T_width=t_width,
            toxic_load=toxic_load, metabolic_rate=metabolic_rate,
            repair_eff=repair_eff,
        )
        current_damage = float(res.damage[0])
        damages.append(current_damage)

        p_death = float(damage.death_probability(current_damage, dt=dt))
        death_probs.append(p_death)
        cum_survival *= (1.0 - p_death)

        if died_step is None and damage.draw_deaths(p_death, rng=rng):
            died_step = step

        if cum_survival < 1e-4:
            break

    # 1. Damage accumulates monotonically in ideal conditions
    assert len(damages) > 10
    assert damages[-1] > damages[0]
    for i in range(len(damages) - 1):
        assert damages[i + 1] >= damages[i]

    # 2. Hazard / death probability rises as damage accumulates
    assert death_probs[-1] > death_probs[0]

    # 3. Cumulative survival probability drops toward zero (lifespan finite)
    assert cum_survival < 1e-3
    assert died_step is not None
    assert died_step < max_steps


def test_thermal_stress_shortens_lifespan():
    """Thermal stress (deviation from T_opt) accelerates damage and shortens lifespan."""
    dt = 1.0
    t_opt = 1.0
    t_width = 0.5
    toxic_load = 0.0
    metabolic_rate = 1.0
    repair_eff = 0.5

    # Agent A: ideal temperature (T_body = T_opt)
    # Agent B: moderate cold stress (T_body = T_opt - 1.5 * T_width)
    # Agent C: severe heat stress (T_body = T_opt + 2.5 * T_width)
    d = np.zeros(3, dtype=np.float32)
    t_bodies = np.array([t_opt, t_opt - 1.5 * t_width, t_opt + 2.5 * t_width], dtype=np.float32)

    steps = 100
    for _ in range(steps):
        damage.accumulate(
            d, rows=None, dt=dt,
            T_body=t_bodies, T_opt=t_opt, T_width=t_width,
            toxic_load=toxic_load, metabolic_rate=metabolic_rate,
            repair_eff=repair_eff,
        )

    # Moderate stress causes more damage than ideal
    assert d[1] > d[0]
    # Severe stress causes more damage than moderate stress
    assert d[2] > d[1]

    # Death probabilities reflect the difference
    p_deaths = damage.death_probability(d, dt=dt)
    assert p_deaths[1] > p_deaths[0]
    assert p_deaths[2] > p_deaths[1]

    # Monte Carlo lifespan comparison
    n_reps = 100
    rng = np.random.default_rng(seed=123)
    lifespans_ideal = []
    lifespans_stressed = []

    for _ in range(n_reps):
        # Ideal agent
        d_ideal = np.array([0.0], dtype=np.float32)
        step = 0
        while True:
            step += 1
            damage.accumulate(
                d_ideal, rows=None, dt=dt,
                T_body=t_opt, T_opt=t_opt, T_width=t_width,
                toxic_load=toxic_load, metabolic_rate=metabolic_rate,
                repair_eff=repair_eff,
            )
            p = float(damage.death_probability(d_ideal[0], dt=dt))
            if damage.draw_deaths(p, rng=rng) or step > 5000:
                lifespans_ideal.append(step)
                break

        # Stressed agent (moderate heat stress: +1.5 * width)
        d_stress = np.array([0.0], dtype=np.float32)
        step = 0
        while True:
            step += 1
            damage.accumulate(
                d_stress, rows=None, dt=dt,
                T_body=t_opt + 1.5 * t_width, T_opt=t_opt, T_width=t_width,
                toxic_load=toxic_load, metabolic_rate=metabolic_rate,
                repair_eff=repair_eff,
            )
            p = float(damage.death_probability(d_stress[0], dt=dt))
            if damage.draw_deaths(p, rng=rng) or step > 5000:
                lifespans_stressed.append(step)
                break

    mean_ideal = np.mean(lifespans_ideal)
    mean_stressed = np.mean(lifespans_stressed)
    assert mean_stressed < mean_ideal * 0.5  # Significantly shortened lifespan


def test_better_repair_eff_lengthens_lifespan_and_costs_energy():
    """Higher repair_eff reduces net damage, lengthens lifespan, and costs more energy."""
    dt = 1.0
    t_opt = 1.0
    t_width = 0.5
    toxic_load = 0.0
    metabolic_rate = 1.0

    # Three agents with low, medium, and high repair efficiency
    effs = np.array([0.1, 0.5, 0.9], dtype=np.float32)
    d = np.zeros(3, dtype=np.float32)

    total_costs = np.zeros(3, dtype=np.float32)
    total_heats = np.zeros(3, dtype=np.float32)

    steps = 150
    for _ in range(steps):
        res = damage.accumulate(
            d, rows=None, dt=dt,
            T_body=t_opt, T_opt=t_opt, T_width=t_width,
            toxic_load=toxic_load, metabolic_rate=metabolic_rate,
            repair_eff=effs,
        )
        total_costs += res.repair_cost
        total_heats += res.heat

        # Every step where repair occurs, repair cost > 0 and heat > 0
        assert np.all(res.repair_cost > 0.0)
        assert np.all(res.heat > 0.0)

    # 1. Higher repair_eff spends more energy (repair is not free)
    assert total_costs[2] > total_costs[1] > total_costs[0]
    # Heat equals repair cost (energy bookkeeping)
    np.testing.assert_allclose(total_heats, total_costs)

    # 2. Higher repair_eff leads to lower accumulated damage
    assert d[2] < d[1] < d[0]

    # 3. Death probability is lower for higher repair_eff
    p = damage.death_probability(d, dt=dt)
    assert p[2] < p[1] < p[0]


def test_monotonic_behaviours():
    """Verify monotonicity across all damage laws and functions."""
    # 1. integrity_from_damage: monotonically decreasing with damage
    d_vals = np.linspace(0.0, 15.0, 50, dtype=np.float32)
    integs = damage.integrity_from_damage(d_vals)
    assert np.isclose(integs[0], 1.0)
    assert np.all(integs >= 0.0) and np.all(integs <= 1.0)
    for i in range(len(integs) - 1):
        assert integs[i + 1] <= integs[i]
    assert integs[-1] < 0.1  # Approaches 0 for high damage

    # 2. death_probability: monotonically increasing with damage and dt
    probs = damage.death_probability(d_vals, dt=1.0)
    assert np.isclose(probs[0], 0.0)
    assert np.all(probs >= 0.0) and np.all(probs <= 1.0)
    for i in range(len(probs) - 1):
        assert probs[i + 1] >= probs[i]
    # Hazard rises steeply: e.g. probability at d=6 is much higher than at d=2
    p_low = float(damage.death_probability(1.5, dt=1.0))
    p_high = float(damage.death_probability(4.5, dt=1.0))
    assert p_high / max(p_low, 1e-6) > 5.0

    # Monotonic in dt
    dt_vals = np.linspace(0.1, 5.0, 20)
    p_dt = [float(damage.death_probability(2.0, dt=t)) for t in dt_vals]
    for i in range(len(p_dt) - 1):
        assert p_dt[i + 1] >= p_dt[i]

    # 3. health: decreases with damage, increases with integrity
    h_dam = [float(damage.health(d, integrity=1.0)) for d in d_vals]
    for i in range(len(h_dam) - 1):
        assert h_dam[i + 1] <= h_dam[i]

    integ_vals = np.linspace(0.0, 1.0, 20, dtype=np.float32)
    h_integ = [float(damage.health(1.0, integrity=i)) for i in integ_vals]
    for i in range(len(h_integ) - 1):
        assert h_integ[i + 1] >= h_integ[i]

    # Perfect health when damage=0 and integrity=1
    assert np.isclose(damage.health(0.0, 1.0), 1.0)
    # Zero health when integrity=0
    assert np.isclose(damage.health(0.0, 0.0), 0.0)

    # 4. accumulate: monotonicity with thermal distance and toxins
    d_base = np.zeros(4, dtype=np.float32)
    t_dists = np.array([0.0, 0.5, 1.5, 3.0], dtype=np.float32)
    damage.accumulate(
        d_base, rows=None, dt=1.0,
        T_body=1.0 + t_dists * 0.5, T_opt=1.0, T_width=0.5,
        toxic_load=0.0, metabolic_rate=1.0, repair_eff=0.0,
    )
    for i in range(len(d_base) - 1):
        assert d_base[i + 1] > d_base[i]

    # Monotonicity with toxic load
    d_tox = np.zeros(3, dtype=np.float32)
    tox_vals = np.array([0.0, 0.5, 2.0], dtype=np.float32)
    damage.accumulate(
        d_tox, rows=None, dt=1.0,
        T_body=1.0, T_opt=1.0, T_width=0.5,
        toxic_load=tox_vals, metabolic_rate=1.0, repair_eff=0.0,
    )
    assert d_tox[2] > d_tox[1] > d_tox[0]


def test_determinism_with_seeded_rng():
    """Stochastic death draws are strictly deterministic when seeded."""
    p_deaths = np.array([0.01, 0.05, 0.2, 0.5, 0.8], dtype=np.float32)

    rng1 = np.random.default_rng(seed=999)
    rng2 = np.random.default_rng(seed=999)

    draws1 = [damage.draw_deaths(p_deaths, rng=rng1) for _ in range(50)]
    draws2 = [damage.draw_deaths(p_deaths, rng=rng2) for _ in range(50)]

    for d1, d2 in zip(draws1, draws2):
        np.testing.assert_array_equal(d1, d2)

    # Different seed produces different draws
    rng3 = np.random.default_rng(seed=111)
    draws3 = [damage.draw_deaths(p_deaths, rng=rng3) for _ in range(50)]
    diffs = sum(not np.array_equal(d1, d3) for d1, d3 in zip(draws1, draws3))
    assert diffs > 0


def test_batch_and_row_selective_update():
    """accumulate correctly indexes rows, leaving unselected agents unmodified."""
    n_agents = 8
    d = np.zeros(n_agents, dtype=np.float32)
    rows = np.array([1, 4, 6])

    t_body = np.full(n_agents, 1.0, dtype=np.float32)
    t_opt = 1.0
    t_width = 0.5
    toxic_load = np.full(n_agents, 0.5, dtype=np.float32)
    metabolic_rate = 1.0
    repair_eff = 0.2

    res = damage.accumulate(
        d, rows=rows, dt=1.0,
        T_body=t_body, T_opt=t_opt, T_width=t_width,
        toxic_load=toxic_load, metabolic_rate=metabolic_rate,
        repair_eff=repair_eff,
    )

    # Unselected rows remain zero
    for r in [0, 2, 3, 5, 7]:
        assert d[r] == 0.0

    # Selected rows were modified in-place and returned
    for r in [1, 4, 6]:
        assert d[r] > 0.0
        assert res.damage[r] == d[r]

    # Returned cost and heat are aligned with rows (length 3)
    assert len(res.repair_cost) == 3
    assert len(res.heat) == 3
    assert np.all(res.repair_cost > 0.0)
    np.testing.assert_allclose(res.heat, res.repair_cost)

    # Test empty rows
    res_empty = damage.accumulate(
        d, rows=np.array([], dtype=np.int64), dt=1.0,
        T_body=t_body, T_opt=t_opt, T_width=t_width,
        toxic_load=toxic_load, metabolic_rate=metabolic_rate,
        repair_eff=repair_eff,
    )
    assert len(res_empty.repair_cost) == 0


def test_irreversibility_diminishing_repair():
    """At high damage, repair effectiveness per unit energy diminishes (irreversibility)."""
    dt = 1.0
    eff = 1.0
    avail_e = 10.0

    # Low damage agent vs high damage agent
    # Zero baseline / thermal / toxin influx to isolate repair efficiency
    d_low = np.array([0.5], dtype=np.float32)
    d_high = np.array([10.0], dtype=np.float32)

    res_low = damage.accumulate(
        d_low, rows=None, dt=dt,
        T_body=1.0, T_opt=1.0, T_width=1.0,
        toxic_load=0.0, metabolic_rate=0.0,
        repair_eff=eff, available_energy=avail_e,
    )
    delta_low = 0.5 - float(res_low.damage[0])
    repair_rate_low = delta_low / float(res_low.repair_cost[0])

    res_high = damage.accumulate(
        d_high, rows=None, dt=dt,
        T_body=1.0, T_opt=1.0, T_width=1.0,
        toxic_load=0.0, metabolic_rate=0.0,
        repair_eff=eff, available_energy=avail_e,
    )
    delta_high = 10.0 - float(res_high.damage[0])
    repair_rate_high = delta_high / float(res_high.repair_cost[0])

    # Repair rate per energy spent is lower when damage is high
    assert repair_rate_high < repair_rate_low


def test_scalar_usage():
    """accumulate and health support scalar inputs seamlessly."""
    res = damage.accumulate(
        0.0, rows=None, dt=1.0,
        T_body=1.0, T_opt=1.0, T_width=0.5,
        toxic_load=0.0, metabolic_rate=1.0,
        repair_eff=0.5,
    )
    assert isinstance(res.damage, float)
    assert isinstance(res.repair_cost, float)
    assert isinstance(res.heat, float)
    assert res.damage > 0.0

    h = damage.health(0.5, 0.9)
    assert isinstance(h, float)
    assert 0.0 < h < 0.9
