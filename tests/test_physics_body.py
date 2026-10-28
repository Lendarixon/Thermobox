"""tests/test_physics_body.py: Tests for thermobox/physics/body.py.

Verifies CONTRACT and Card A requirements:
- mass closure over 1000 steps (initial body + ingested = body + waste)
- energy accounting (fuel decrease = useful + heat)
- higher temperature increases decay rate (Arrhenius) within range
- starvation path reduces integrity
- determinism
- Liebig essential deficit
- local stubs for el and phys (isolated from sibling cards)
"""
import numpy as np


def test_fuel_coverage_does_not_also_burn_structural_mass():
    from thermobox.physics.elements import generate_elements
    el = generate_elements(8, 1)
    body = init_body(1, 8)
    new_body(body, 0, el, 100.0, np.ones(8), fuel0=100.0)
    before = body.body_el.copy()
    result = metabolize(body, 0, el=el, heat_exchange_k=0.0)
    np.testing.assert_array_equal(body.body_el, before)
    assert np.sum(result.waste_el) == 0
    assert body.fuel[0] < 100


def test_unfueled_mineral_structure_deteriorates_without_creating_exergy():
    from thermobox.physics.elements import generate_elements
    el = generate_elements(8, 1)
    body = init_body(1, 8)
    new_body(body, 0, el, 100.0, np.ones(8), fuel0=0.0)
    before = body.body_el.copy()
    result = metabolize(body, 0, el=el, heat_exchange_k=0.0, structural_energy_per_mass=0.0)
    assert result.starved_mask and body.integrity[0] < 1
    assert result.heat == result.catabolic_energy == result.useful_work == 0
    np.testing.assert_allclose(body.body_el[0] + result.waste_el, before[0], atol=2e-6)
import pytest

from thermobox.physics.body import (
    Body,
    init_body,
    new_body,
    body_mass,
    metabolize,
    ingest,
    essential_deficit,
    death_mask,
    arrhenius,
)


class ElementStub:
    """Local stub for ElementTable conforming to CONTRACT."""

    def __init__(self, n: int = 10, seed: int = 42):
        rng = np.random.default_rng(seed)
        self.E = n
        self.mass = rng.uniform(1.0, 50.0, size=n).astype(np.float32)
        self.radius = rng.uniform(0.5, 2.0, size=n).astype(np.float32)
        self.eneg = rng.uniform(0.7, 4.0, size=n).astype(np.float32)
        self.cp = rng.uniform(0.1, 1.0, size=n).astype(np.float32)
        self.bond_scale = rng.uniform(1.0, 10.0, size=n).astype(np.float32)
        self.valence = rng.integers(1, 5, size=n, dtype=np.int8)


class PhysiologyStub:
    """Local stub for physiology dictionary/object conforming to CONTRACT."""

    def __init__(
        self,
        enzyme_eff: float = 1.0,
        T_opt: float = 1.0,
        T_width: float = 0.5,
        repair_eff: float = 0.8,
        assim_eff: float = 0.8,
        surface_k: float = 0.1,
        fecundity: float = 0.5,
        fuel_capacity_per_mass: float = 2.0,
    ):
        self.enzyme_eff = float(enzyme_eff)
        self.T_opt = float(T_opt)
        self.T_width = float(T_width)
        self.repair_eff = float(repair_eff)
        self.assim_eff = float(assim_eff)
        self.surface_k = float(surface_k)
        self.fecundity = float(fecundity)
        self.fuel_capacity_per_mass = float(fuel_capacity_per_mass)

    def __getitem__(self, key):
        return getattr(self, key)

    def get(self, key, default=None):
        return getattr(self, key, default)


def test_init_body_and_new_body():
    n_cap = 50
    E = 12
    el = ElementStub(n=E, seed=123)
    body = init_body(n_cap, E)

    assert isinstance(body, Body)
    assert isinstance(body, dict)
    assert body.body_el.shape == (n_cap, E)
    assert body.integrity.shape == (n_cap,)
    assert body.fuel.shape == (n_cap,)
    assert body.T_body.shape == (n_cap,)
    assert body.damage.shape == (n_cap,)

    # Dict access vs attr access
    assert np.array_equal(body["body_el"], body.body_el)

    # Initialize row 0
    template = np.array([0.4, 0.3, 0.2, 0.1] + [0.0] * (E - 4), dtype=np.float32)
    new_body(body, 0, el, mass0=20.0, template_fractions=template, fuel0=5.0, T_body=1.2)

    assert np.isclose(body_mass(body, 0), 20.0, rtol=1e-5)
    assert np.isclose(body.integrity[0], 1.0)
    assert np.isclose(body.fuel[0], 5.0)
    assert np.isclose(body.T_body[0], 1.2)
    assert np.isclose(body.damage[0], 0.0)

    # Vectorized initialization on rows 1..3
    rows = [1, 2, 3]
    masses = [10.0, 15.0, 25.0]
    new_body(body, rows, el, mass0=masses, template_fractions=template)
    m_vec = body_mass(body, rows)
    assert np.allclose(m_vec, masses, rtol=1e-5)


def test_mass_closure_1000_steps():
    """Verify exact mass conservation over 1000 steps: initial body + ingested = body + waste."""
    E = 10
    rng = np.random.default_rng(999)
    el = ElementStub(n=E, seed=42)
    phys = PhysiologyStub(enzyme_eff=1.0)

    body = init_body(1, E)
    template = rng.uniform(0.1, 1.0, size=E).astype(np.float32)
    template /= np.sum(template)

    mass0 = 50.0
    new_body(body, 0, el, mass0=mass0, template_fractions=template, fuel0=10.0)

    initial_body_el = body.body_el[0].copy()
    total_ingested = np.zeros(E, dtype=np.float64)
    total_waste = np.zeros(E, dtype=np.float64)

    for step in range(1000):
        # Ingestion step with random food
        if step % 2 == 0:
            food_el = rng.uniform(0.01, 0.2, size=E).astype(np.float32)
            fuel_val = float(rng.uniform(0.5, 2.0))
            waste_ing = ingest(body, 0, food_el, fuel_value=fuel_val, assim_eff=0.85)
            total_ingested += food_el
            total_waste += waste_ing

        # Metabolism step
        heat, waste_met, starved = metabolize(
            body,
            0,
            T_env=1.0,
            dt=0.1,
            phys=phys,
            el=el,
            fuel_release_energy_per_unit=1.5,
            k0=0.05,
            dissipation_fraction=0.25,
            catabolism_efficiency=0.6,
        )
        total_waste += waste_met

    final_body_el = body.body_el[0].astype(np.float64)

    # Element-by-element closure
    mass_in = initial_body_el.astype(np.float64) + total_ingested
    mass_out = final_body_el + total_waste

    assert np.allclose(mass_in, mass_out, rtol=1e-4, atol=1e-5)
    # Total mass closure
    assert np.isclose(np.sum(mass_in), np.sum(mass_out), rtol=1e-5)


def test_energy_accounting():
    """Verify fuel decrease = useful + heat."""
    E = 8
    el = ElementStub(n=E, seed=1)
    phys = PhysiologyStub(enzyme_eff=1.0)
    body = init_body(1, E)

    template = np.ones(E, dtype=np.float32) / E
    fuel_start = 100.0
    dissip_fraction = 0.3
    new_body(body, 0, el, mass0=10.0, template_fractions=template, fuel0=fuel_start)

    result = metabolize(
        body,
        0,
        T_env=1.0,
        dt=1.0,
        phys=phys,
        el=el,
        k0=0.1,
        dissipation_fraction=dissip_fraction,
    )
    heat, waste, starved = result

    fuel_end = body.fuel[0]
    fuel_decrease = fuel_start - fuel_end
    # The public store is float32; subtraction quantizes a small debit from 100.
    rounding = 2 * float(np.spacing(np.float32(fuel_start)))

    assert fuel_decrease > 0
    assert not starved

    # Heat is dissipation_fraction * fuel_decrease
    assert np.isclose(heat, fuel_decrease * dissip_fraction, rtol=1e-5, atol=rounding)

    # Independently returned work, rather than defining work as the residual.
    useful = result.useful_work
    assert np.isclose(useful, fuel_decrease * (1.0 - dissip_fraction), rtol=1e-5, atol=rounding)

    # Energy accounting balance: fuel_decrease = useful + heat
    assert np.isclose(fuel_decrease, useful + heat, rtol=1e-6, atol=rounding)


def test_arrhenius_temperature_dependence():
    """Verify higher temperature increases decay rate (Arrhenius) within range."""
    # Direct Arrhenius check
    Ea = 1.0
    r_t1 = arrhenius(Ea, T=1.0)
    r_t2 = arrhenius(Ea, T=2.0)
    r_t3 = arrhenius(Ea, T=3.0)
    assert r_t2 > r_t1
    assert r_t3 > r_t2

    # Higher Ea decreases rate
    assert arrhenius(Ea=2.0, T=1.0) < arrhenius(Ea=1.0, T=1.0)

    # In metabolize: test two bodies at T=1.0 vs T=2.0
    E = 8
    el = ElementStub(n=E, seed=2)
    phys = PhysiologyStub()
    body = init_body(2, E)
    template = np.ones(E, dtype=np.float32) / E

    new_body(body, 0, el, mass0=20.0, template_fractions=template, fuel0=50.0, T_body=1.0)
    new_body(body, 1, el, mass0=20.0, template_fractions=template, fuel0=50.0, T_body=2.0)

    # Step both with small dt so fuel remains
    heat, waste, starved = metabolize(body, [0, 1], T_env=[1.0, 2.0], dt=0.5, phys=phys, el=el, Ea=1.0)

    # Body 1 (T=2.0) had higher metabolic decay, burning more fuel and releasing more heat
    fuel_burned_cold = 50.0 - body.fuel[0]
    fuel_burned_warm = 50.0 - body.fuel[1]

    assert fuel_burned_warm > fuel_burned_cold
    assert heat[1] > heat[0]


def test_starvation_reduces_integrity():
    """Verify starvation consumes structural matter, reduces integrity, and triggers death threshold."""
    E = 8
    el = ElementStub(n=E, seed=3)
    phys = PhysiologyStub()
    body = init_body(1, E)
    template = np.ones(E, dtype=np.float32) / E

    mass0 = 10.0
    # Start with 0 fuel -> starvation immediately
    new_body(body, 0, el, mass0=mass0, template_fractions=template, fuel0=0.0)

    assert body.integrity[0] == 1.0
    assert not death_mask(body, 0)

    # Run steps under starvation
    prev_integrity = body.integrity[0]
    for step in range(5):
        heat, waste, starved = metabolize(
            body,
            0,
            dt=1.0,
            phys=phys,
            el=el,
            k0=0.2,
            catabolism_efficiency=0.4,
        )
        assert starved
        assert body.integrity[0] < prev_integrity
        prev_integrity = body.integrity[0]

    # Prolonged starvation drives integrity below 0.2
    for _ in range(50):
        metabolize(body, 0, dt=1.0, phys=phys, el=el, k0=0.5)

    assert body.integrity[0] < 0.2
    assert death_mask(body, 0)


def test_essential_deficit_liebig():
    """Verify Liebig at body level: limiting element fraction and deficit."""
    E = 5
    body = init_body(1, E)

    # Template requires 40% element 0, 30% element 1, 20% element 2, 10% element 3, 0% element 4
    template = np.array([0.4, 0.3, 0.2, 0.1, 0.0], dtype=np.float32)

    # Case 1: Perfect match
    body.body_el[0] = np.array([40.0, 30.0, 20.0, 10.0, 0.0], dtype=np.float32)
    defic = essential_deficit(body, 0, template)
    assert np.isclose(float(defic), 1.0)
    assert np.isclose(defic.deficit, 0.0)
    assert np.isclose(defic.limiting_fraction, 1.0)

    # Case 2: Element 1 is half of what it should be (limiting)
    # Total mass = 40 + 15 + 20 + 10 = 85.
    # Fraction 1 = 15 / 85 = 0.17647; target = 0.30; ratio = 0.17647 / 0.3 = 0.5882
    body.body_el[0] = np.array([40.0, 15.0, 20.0, 10.0, 0.0], dtype=np.float32)
    defic = essential_deficit(body, 0, template)
    assert defic.limiting_element == 1
    assert defic.limiting_fraction < 1.0
    assert np.isclose(defic.deficit, 1.0 - defic.limiting_fraction)
    # Growth rate is scaled directly by the float value
    growth_scale = float(defic)
    assert 0.5 < growth_scale < 0.7

    # Case 3: Essential element completely missing
    body.body_el[0] = np.array([40.0, 0.0, 20.0, 10.0, 0.0], dtype=np.float32)
    defic = essential_deficit(body, 0, template)
    assert defic.limiting_element == 1
    assert np.isclose(float(defic), 0.0)
    assert np.isclose(defic.deficit, 1.0)

    # Case 4: Empty body
    body.body_el[0] = 0.0
    defic = essential_deficit(body, 0, template)
    assert np.isclose(float(defic), 0.0)
    assert np.isclose(defic.deficit, 1.0)


def test_ingest_capacity_and_conservation():
    """Verify ingest obeys capacity and conserves all matter."""
    E = 4
    body = init_body(1, E)
    body.body_el[0] = np.array([5.0, 5.0, 0.0, 0.0], dtype=np.float32)  # mass = 10.0
    capacity = 15.0  # headroom is 5.0

    food = np.array([5.0, 5.0, 5.0, 5.0], dtype=np.float32)  # total mass = 20.0
    waste = ingest(body, 0, food, fuel_value=10.0, assim_eff=0.7, capacity=capacity)

    # Headroom was 5.0, so 5.0 incorporated, 15.0 to waste
    assert np.isclose(body_mass(body, 0), capacity)
    assert np.isclose(np.sum(waste), 15.0)

    # Mass conservation: 10 + 20 = 15 + 15
    assert np.isclose(10.0 + np.sum(food), body_mass(body, 0) + np.sum(waste))

    # Fuel gain
    assert np.isclose(body.fuel[0], 1.75)
    assert np.isclose(waste.heat, 0.75)
    assert np.isclose(waste.fuel, 7.5)


def test_determinism():
    """Verify identical seeds and calls yield bit-for-bit identical results."""
    def run_sim(seed: int):
        rng = np.random.default_rng(seed)
        E = 8
        el = ElementStub(n=E, seed=seed)
        phys = PhysiologyStub()
        body = init_body(5, E)
        tmpl = rng.uniform(0.1, 1.0, size=E).astype(np.float32)
        new_body(body, np.arange(5), el, mass0=15.0, template_fractions=tmpl, fuel0=20.0)

        heats, wastes = [], []
        for _ in range(20):
            food = rng.uniform(0.1, 0.5, size=E).astype(np.float32)
            ingest(body, 0, food, fuel_value=2.0, assim_eff=0.8)
            res = metabolize(body, np.arange(5), T_env=1.1, dt=0.5, phys=phys, el=el)
            heats.append(res.heat.copy())
            wastes.append(res.waste_el.copy())

        return body.body_el.copy(), body.fuel.copy(), body.integrity.copy(), heats, wastes

    b_el1, f1, int1, h1, w1 = run_sim(42)
    b_el2, f2, int2, h2, w2 = run_sim(42)

    assert np.array_equal(b_el1, b_el2)
    assert np.array_equal(f1, f2)
    assert np.array_equal(int1, int2)
    for h_a, h_b in zip(h1, h2):
        assert np.array_equal(h_a, h_b)
    for w_a, w_b in zip(w1, w2):
        assert np.array_equal(w_a, w_b)
