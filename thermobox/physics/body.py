"""thermobox/physics/body.py: Agent body composition, metabolism, ingestion, and Liebig deficit.

Follows the PHYSICS_PLAN and prompts/t_phys2.md CONTRACT.
Uses reduced units: k_B = 1.0.
"""
from __future__ import annotations

from typing import Any
import numpy as np
from .physiology import basal_cost_factor, PHYSIOLOGY_RANGES


class Body(dict):
    """Container for agent body state arrays adhering to CONTRACT.

    Fields (SoA layout):
        body_el: np.ndarray (N, E), float32 - mass of each element in the body (structure + stores)
        integrity: np.ndarray (N,), float32 - fraction of structural matter intact (0..1)
        fuel: np.ndarray (N,), float32 - chemical energy store in energy units
        T_body: np.ndarray (N,), float32 - body temperature
        damage: np.ndarray (N,), float32 - accumulated damage (>= 0, drives ageing)
        mass0: np.ndarray (N,), float32 - baseline structural mass from new_body
    """

    def __init__(self, n_cap: int, E: int):
        super().__init__()
        self["n_cap"] = int(n_cap)
        self["E"] = int(E)
        self["body_el"] = np.zeros((n_cap, E), dtype=np.float32)
        self["integrity"] = np.zeros(n_cap, dtype=np.float32)
        self["fuel"] = np.zeros(n_cap, dtype=np.float32)
        self["T_body"] = np.ones(n_cap, dtype=np.float32)
        self["damage"] = np.zeros(n_cap, dtype=np.float32)
        self["mass0"] = np.zeros(n_cap, dtype=np.float32)

    def __getattr__(self, name: str) -> Any:
        if name in self:
            return self[name]
        raise AttributeError(f"'Body' object has no attribute '{name}'")

    def __setattr__(self, name: str, value: Any) -> None:
        self[name] = value


class WasteArray(np.ndarray):
    """Subclass of np.ndarray with a .heat attribute for thermal bookkeeping."""

    heat: float = 0.0

    def __new__(cls, input_array, heat: float = 0.0, fuel: float = 0.0):
        obj = np.asarray(input_array, dtype=np.float32).view(cls)
        obj.heat = float(heat)
        obj.fuel = float(fuel)
        return obj

    def __array_finalize__(self, obj):
        if obj is None:
            return
        self.heat = getattr(obj, "heat", 0.0)
        self.fuel = getattr(obj, "fuel", 0.0)


class MetabolismResult(tuple):
    """3-tuple (heat, waste_el, starved_mask) with additional metadata attributes.

    Unpacks cleanly as `heat, waste_el, starved_mask = metabolize(...)`.
    Attributes:
        heat: heat energy released to the environment cell.
        waste_el: waste element masses returned to the cell.
        starved_mask: boolean mask/flag indicating fuel deficit.
        dead_mask: boolean mask/flag indicating integrity < 0.2.
    """

    def __new__(cls, heat, waste_el, starved_mask, dead_mask=None):
        return super().__new__(cls, (heat, waste_el, starved_mask))

    def __init__(self, heat, waste_el, starved_mask, dead_mask=None):
        self.heat = heat
        self.waste_el = waste_el
        self.starved_mask = starved_mask
        self.dead_mask = dead_mask


class LiebigDeficit(float):
    """Float representing the Liebig limiting fraction (0..1) with rich attributes.

    Evaluated as a float: returns min over essential elements (limiting fraction),
    scaling growth and repair rates directly.
    Attributes:
        limiting_fraction: min over essential elements (0..1).
        deficit: 1.0 - limiting_fraction (0..1).
        limiting_element: element index of the most deficient element.
        ratios: per-element proportion ratios.
    """

    limiting_fraction: float
    deficit: float
    limiting_element: int
    ratios: np.ndarray

    def __new__(cls, limiting_fraction: float, deficit: float, limiting_element: int, ratios: np.ndarray):
        obj = super().__new__(cls, float(limiting_fraction))
        obj.limiting_fraction = float(limiting_fraction)
        obj.deficit = float(deficit)
        obj.limiting_element = int(limiting_element)
        obj.ratios = np.asarray(ratios, dtype=np.float32)
        return obj


def arrhenius(Ea: float, T: float | np.ndarray, A: float = 1.0) -> float | np.ndarray:
    """Arrhenius rate law in reduced units (k_B = 1.0): rate = A * exp(-Ea / T).

    Parameters:
        Ea: Activation energy barrier in reduced energy units.
        T: Temperature in reduced temperature units (clipped >= 1e-6).
        A: Pre-exponential frequency factor (default 1.0).
    """
    T_arr = np.asarray(T, dtype=np.float32)
    T_safe = np.maximum(T_arr, 1e-6)
    rate = A * np.exp(-Ea / T_safe)
    if np.ndim(T) == 0:
        return float(rate)
    return rate


def init_body(n_cap: int, E: int) -> Body:
    """Initialize agent body arrays adhering to CONTRACT.

    Parameters:
        n_cap: Capacity (maximum number of agent rows).
        E: Number of chemical elements in the world.

    Returns:
        Body container with float32 arrays.
    """
    return Body(n_cap=n_cap, E=E)


def new_body(
    body: Body,
    rows: int | list[int] | np.ndarray | slice,
    el: Any,
    mass0: float | list[float] | np.ndarray,
    template_fractions: np.ndarray,
    fuel0: float | list[float] | np.ndarray = 0.0,
    T_body: float | list[float] | np.ndarray = 1.0,
) -> Body:
    """Set structural composition from a template scaled to initial mass mass0.

    Parameters:
        body: Body state object.
        rows: Row index, indices, or slice to initialize.
        el: Elements table or stub.
        mass0: Total initial structural mass (scalar or matching rows).
        template_fractions: Normalized or unnormalized mass fractions per element (shape (E,) or (N, E)).
        fuel0: Initial fuel chemical energy store (default 0.0).
        T_body: Initial body temperature (default 1.0).

    Returns:
        body (mutated in-place).
    """
    tf = np.asarray(template_fractions, dtype=np.float32)
    if tf.ndim == 1:
        s = np.sum(tf)
        tf_norm = tf / s if s > 0 else np.ones(body.E, dtype=np.float32) / body.E
    else:
        s = np.sum(tf, axis=-1, keepdims=True)
        tf_norm = np.where(s > 0, tf / s, 1.0 / body.E)

    m0 = np.asarray(mass0, dtype=np.float32)

    if isinstance(rows, (int, np.integer)):
        idx = int(rows)
        body.body_el[idx] = m0 * tf_norm
        body.integrity[idx] = 1.0
        body.damage[idx] = 0.0
        body.fuel[idx] = float(np.asarray(fuel0, dtype=np.float32))
        body.T_body[idx] = float(np.asarray(T_body, dtype=np.float32))
        body.mass0[idx] = float(m0)
    else:
        if isinstance(rows, slice):
            r_indices = np.arange(body.n_cap)[rows]
        else:
            r_indices = np.asarray(rows)
            if r_indices.dtype == bool:
                r_indices = np.where(r_indices)[0]
            r_indices = r_indices.astype(np.intp)

        n_rows = len(r_indices)
        if m0.ndim == 0:
            m0_vec = np.full(n_rows, m0, dtype=np.float32)
        else:
            m0_vec = m0

        if tf_norm.ndim == 1:
            body.body_el[r_indices] = m0_vec[:, None] * tf_norm[None, :]
        else:
            body.body_el[r_indices] = m0_vec[:, None] * tf_norm

        body.integrity[r_indices] = 1.0
        body.damage[r_indices] = 0.0
        body.fuel[r_indices] = np.asarray(fuel0, dtype=np.float32)
        body.T_body[r_indices] = np.asarray(T_body, dtype=np.float32)
        body.mass0[r_indices] = m0_vec

    return body


def body_mass(body: Body | np.ndarray, rows: int | list[int] | np.ndarray | slice | None = None) -> float | np.ndarray:
    """Compute total body mass (sum over all constituent element masses).

    Parameters:
        body: Body instance, or 1D/2D array of element masses.
        rows: Optional row index or collection of row indices.

    Returns:
        float if single row, or ndarray of masses.
    """
    if isinstance(body, np.ndarray):
        if body.ndim == 1:
            return float(np.sum(body))
        if rows is not None:
            return np.sum(body[rows], axis=-1)
        return np.sum(body, axis=-1)

    arr = body.body_el
    if rows is None:
        return np.sum(arr, axis=-1)
    if isinstance(rows, (int, np.integer)):
        return float(np.sum(arr[int(rows)]))
    return np.sum(arr[rows], axis=-1)


def metabolize(
    body: Body,
    rows: int | list[int] | np.ndarray | slice | None = None,
    T_env: float | np.ndarray = 1.0,
    dt: float = 1.0,
    phys: Any = None,
    el: Any = None,
    fuel_release_energy_per_unit: float = 1.0,
    fuel_el_fractions: np.ndarray | None = None,
    k0: float = 0.005,
    Ea: float = 1.0,
    dissipation_fraction: float = 0.2,
    catabolism_efficiency: float = 0.5,
    heat_exchange_k: float = 0.1,
) -> MetabolismResult:
    """Execute one metabolism step for selected agent rows.

    Basal cost = structural decay:
        rate = k0 * body_mass * enzyme_eff * arrhenius(Ea, T_body)
    Fuel burned produces heat (dissipation_fraction) and waste matter returned as waste_el
    proportionally to fuel_el_fractions (or current body composition).

    Starvation:
        If fuel <= 0, structural matter is consumed (catabolism) with lower efficiency
        (catabolism_efficiency), integrity falls, and death mask is set when integrity < 0.2.

    Heat exchange:
        Exchanges heat with T_env based on surface area ~ mass**(2/3).

    Returns:
        MetabolismResult (heat, waste_el, starved_mask) with .dead_mask.
        Additional ledger entries: useful_work (exported work), catabolic_energy
        (structural chemical input), exchange_heat (signed body-to-cell heat),
        waste_heat (sensible heat carried by waste). The caller must credit
        exchange_heat and waste_heat to the cell; heat is chemical dissipation.
    """
    is_scalar = isinstance(rows, (int, np.integer))
    if is_scalar:
        r_indices = np.array([int(rows)], dtype=np.intp)
    elif rows is None:
        r_indices = np.arange(body.n_cap, dtype=np.intp)
    elif isinstance(rows, slice):
        r_indices = np.arange(body.n_cap, dtype=np.intp)[rows]
    else:
        r_indices = np.asarray(rows)
        if r_indices.dtype == bool:
            r_indices = np.where(r_indices)[0]
        r_indices = r_indices.astype(np.intp)

    if not np.isfinite(dt) or dt < 0.0:
        raise ValueError("dt must be finite and nonnegative")

    n_rows = len(r_indices)
    E = body.E

    # Extract enzyme_eff from phys
    if phys is None:
        enzyme_eff = np.ones(n_rows, dtype=np.float32)
    elif isinstance(phys, dict):
        ee = phys.get("enzyme_eff", 1.0)
        ee_arr = np.asarray(ee, dtype=np.float32)
        if ee_arr.ndim > 0 and len(ee_arr) == body.n_cap:
            enzyme_eff = ee_arr[r_indices]
        elif ee_arr.ndim > 0 and len(ee_arr) == n_rows:
            enzyme_eff = ee_arr
        else:
            enzyme_eff = np.full(n_rows, float(ee), dtype=np.float32)
    else:
        ee = getattr(phys, "enzyme_eff", 1.0)
        ee_arr = np.asarray(ee, dtype=np.float32)
        if ee_arr.ndim > 0 and len(ee_arr) == body.n_cap:
            enzyme_eff = ee_arr[r_indices]
        elif ee_arr.ndim > 0 and len(ee_arr) == n_rows:
            enzyme_eff = ee_arr
        else:
            enzyme_eff = np.full(n_rows, float(ee), dtype=np.float32)

    # T_env vector
    T_env_arr = np.asarray(T_env, dtype=np.float32)
    if T_env_arr.ndim > 0 and len(T_env_arr) == body.n_cap:
        t_env_vec = T_env_arr[r_indices]
    elif T_env_arr.ndim > 0 and len(T_env_arr) == n_rows:
        t_env_vec = T_env_arr
    else:
        t_env_vec = np.full(n_rows, float(T_env_arr), dtype=np.float32)

    heat_out = np.zeros(n_rows, dtype=np.float32)
    waste_el_out = np.zeros((n_rows, E), dtype=np.float32)
    starved_mask_out = np.zeros(n_rows, dtype=bool)
    dead_mask_out = np.zeros(n_rows, dtype=bool)
    useful_work = np.zeros(n_rows, dtype=np.float64)
    catabolic_energy = np.zeros(n_rows, dtype=np.float64)
    exchange_heat = np.zeros(n_rows, dtype=np.float64)
    waste_heat = np.zeros(n_rows, dtype=np.float64)

    m = np.sum(body.body_el[r_indices], axis=-1)
    T_b = body.T_body[r_indices]

    # Improvements such as repair and storage capacity require maintenance,
    # even when the enzyme-efficiency entry is held fixed.
    phys_values = (phys if isinstance(phys, dict) else
                   {key: getattr(phys, key) for key in PHYSIOLOGY_RANGES if hasattr(phys, key)})
    maintenance = basal_cost_factor(phys_values)
    if maintenance.ndim > 0 and len(maintenance) == body.n_cap:
        maintenance = maintenance[r_indices]
    # Arrhenius rate law in reduced units
    rates = k0 * m * enzyme_eff * maintenance * arrhenius(Ea, T_b, A=1.0)
    energy_needed = rates * float(dt)

    fuel_scale = max(1e-6, float(fuel_release_energy_per_unit))
    catab_eff = max(1e-4, float(catabolism_efficiency))
    dissip_frac = np.clip(float(dissipation_fraction), 0.0, 1.0)

    for k in range(n_rows):
        r = r_indices[k]
        needed = energy_needed[k]
        curr_fuel = body.fuel[r]
        curr_m = m[k]

        if curr_fuel >= needed:
            # Full fuel coverage
            fuel_burned = needed
            body.fuel[r] -= fuel_burned
            fuel_heat = fuel_burned * dissip_frac
            heat_out[k] = fuel_heat
            useful_work[k] = fuel_burned * (1.0 - dissip_frac)
            starved_mask_out[k] = False

            fuel_mass_burned = fuel_burned / fuel_scale
            if fuel_el_fractions is not None:
                if fuel_el_fractions.ndim == 2:
                    frac = fuel_el_fractions[r if len(fuel_el_fractions) == body.n_cap else k]
                else:
                    frac = fuel_el_fractions
                s_frac = np.sum(frac)
                frac = frac / s_frac if s_frac > 0 else np.ones(E, dtype=np.float32) / E
            else:
                frac = body.body_el[r] / curr_m if curr_m > 0 else np.ones(E, dtype=np.float32) / E

            el_loss = np.minimum(body.body_el[r], fuel_mass_burned * frac)
            body.body_el[r] -= el_loss
            waste_el_out[k] = el_loss

        else:
            # Starvation: fuel <= 0 or insufficient
            starved_mask_out[k] = True
            fuel_burned = max(0.0, curr_fuel)
            body.fuel[r] = 0.0
            fuel_heat = fuel_burned * dissip_frac

            # Burn whatever fuel remained
            fuel_mass_burned = fuel_burned / fuel_scale
            if fuel_el_fractions is not None:
                if fuel_el_fractions.ndim == 2:
                    frac = fuel_el_fractions[r if len(fuel_el_fractions) == body.n_cap else k]
                else:
                    frac = fuel_el_fractions
                s_frac = np.sum(frac)
                frac = frac / s_frac if s_frac > 0 else np.ones(E, dtype=np.float32) / E
            else:
                frac = body.body_el[r] / curr_m if curr_m > 0 else np.ones(E, dtype=np.float32) / E

            el_fuel_loss = np.minimum(body.body_el[r], fuel_mass_burned * frac)
            body.body_el[r] -= el_fuel_loss
            waste_el_out[k] += el_fuel_loss

            # Deficit satisfied by structural matter catabolism
            deficit = needed - fuel_burned
            catab_yield = catab_eff * fuel_scale
            struct_mass_needed = deficit / catab_yield

            curr_m_after_fuel = np.sum(body.body_el[r])
            catab_mass_actual = min(curr_m_after_fuel, struct_mass_needed)

            catab_frac = (
                body.body_el[r] / curr_m_after_fuel
                if curr_m_after_fuel > 0
                else np.ones(E, dtype=np.float32) / E
            )
            el_catab_loss = np.minimum(body.body_el[r], catab_mass_actual * catab_frac)
            body.body_el[r] -= el_catab_loss
            waste_el_out[k] += el_catab_loss

            # Dissipated heat from catabolism
            catab_gross_energy = catab_mass_actual * fuel_scale
            catab_useful = catab_mass_actual * catab_yield
            catab_heat = (catab_gross_energy - catab_useful) + catab_useful * dissip_frac
            heat_out[k] = fuel_heat + catab_heat
            catabolic_energy[k] = catab_gross_energy
            useful_work[k] = (fuel_burned + catab_useful) * (1.0 - dissip_frac)

            # Integrity decay
            ref_m = body.mass0[r] if body.mass0[r] > 0 else max(1e-6, curr_m)
            integrity_loss = catab_mass_actual / ref_m
            body.integrity[r] = np.clip(body.integrity[r] - integrity_loss, 0.0, 1.0)

        # Death mask threshold
        if body.integrity[r] < 0.2:
            dead_mask_out[k] = True

        # Waste leaves at the body's temperature. Return its sensible heat
        # separately from chemical dissipation, using the element cp values.
        cp_el = np.asarray(getattr(el, "cp", np.ones(E)), dtype=np.float64)
        waste_heat[k] = float(np.dot(waste_el_out[k], cp_el)) * float(body.T_body[r])

        # Thermal exchange with environment: surface ~ mass**(2/3)
        body_m_final = np.sum(body.body_el[r])
        if body_m_final > 0:
            surface = body_m_final ** (2.0 / 3.0)
            cap = float(np.dot(body.body_el[r], cp_el))
            old_T = float(body.T_body[r])
            conductance = max(0.0, float(heat_exchange_k)) * surface
            if cap > 0.0:
                decay = np.exp(-dt * conductance / cap)
                body.T_body[r] = t_env_vec[k] + (old_T - t_env_vec[k]) * decay
                exchange_heat[k] = cap * (old_T - float(body.T_body[r]))

    if is_scalar:
        result = MetabolismResult(
            heat=float(heat_out[0]),
            waste_el=waste_el_out[0],
            starved_mask=bool(starved_mask_out[0]),
            dead_mask=bool(dead_mask_out[0]),
        )
    else:
        result = MetabolismResult(heat_out, waste_el_out, starved_mask_out, dead_mask_out)
    for name, values in (("useful_work", useful_work), ("catabolic_energy", catabolic_energy),
                         ("exchange_heat", exchange_heat), ("waste_heat", waste_heat)):
        setattr(result, name, float(values[0]) if is_scalar else values)
    return result


def ingest(
    body: Body,
    row: int,
    substance_el_masses: np.ndarray,
    fuel_value: float,
    assim_eff: float,
    capacity: float | None = None,
    return_heat: bool = False,
) -> WasteArray | tuple[WasteArray, float]:
    """Ingest a substance into the body with strict element mass conservation.

    Adds incorporable element masses to body_el (up to capacity if given),
    adds accepted_fuel_value * assim_eff to fuel, and sends rejected matter
    and its chemical energy to waste. Incoming sensible heat must be transferred
    by the caller; incorporation leaves T_body unchanged.

    Parameters:
        body: Body instance.
        row: Agent row index.
        substance_el_masses: Element masses of the ingested substance (shape (E,)).
        fuel_value: Total chemical energy contained in substance.
        assim_eff: Assimilation efficiency in [0, 1].
        capacity: Optional maximum body mass limit.
        return_heat: If True, returns (waste_el, heat). If False, returns WasteArray with .heat.

    Returns:
        WasteArray of shape (E,) with .heat (assimilation dissipation) and
        .fuel (chemical energy retained by rejected food).
    """
    substance = np.asarray(substance_el_masses, dtype=np.float32)
    if (substance.shape != (body.E,) or np.any(~np.isfinite(substance))
            or np.any(substance < 0) or not np.isfinite(fuel_value) or fuel_value < 0):
        raise ValueError("food must have finite nonnegative element masses and energy")
    sub_mass = np.sum(substance)
    if sub_mass == 0.0 and fuel_value > 0.0:
        raise ValueError("food energy requires matter")
    curr_mass = np.sum(body.body_el[row])

    if capacity is not None:
        if not np.isfinite(capacity) or capacity < 0:
            raise ValueError("capacity must be finite and nonnegative")
        avail_space = max(0.0, capacity - curr_mass)
        if sub_mass > avail_space:
            frac = avail_space / sub_mass if sub_mass > 0 else 0.0
            incorporated = substance * frac
            waste_el = substance - incorporated
        else:
            incorporated = substance.copy()
            waste_el = np.zeros_like(substance)
    else:
        incorporated = substance.copy()
        waste_el = np.zeros_like(substance)

    # Strict mass conservation: body gains incorporated, rest leaves as waste
    body.body_el[row] += incorporated

    # Energy assimilation
    eff = np.clip(float(assim_eff), 0.0, 1.0)
    accepted_fraction = float(np.sum(incorporated)) / float(sub_mass) if sub_mass > 0 else 0.0
    accepted_energy = float(fuel_value) * accepted_fraction
    fuel_gain = accepted_energy * eff
    heat_dissipated = accepted_energy * (1.0 - eff)
    body.fuel[row] += fuel_gain

    waste_res = WasteArray(waste_el, heat=heat_dissipated,
                          fuel=float(fuel_value) - accepted_energy)
    if return_heat:
        return waste_res, heat_dissipated
    return waste_res


def essential_deficit(
    body: Body,
    row: int,
    template_fractions: np.ndarray,
) -> LiebigDeficit:
    """Compute Liebig limiting element fraction and deficit at the body level.

    Evaluates Liebig's Law of the Minimum: growth and repair rates are limited
    by the scarcest essential structural element relative to the template proportion.

    Parameters:
        body: Body state object.
        row: Agent row index.
        template_fractions: Required element mass fractions (shape (E,)).

    Returns:
        LiebigDeficit (float equal to limiting fraction in 0..1, with .deficit and .limiting_element).
    """
    t = np.asarray(template_fractions, dtype=np.float32)
    t_sum = np.sum(t)
    t_norm = t / t_sum if t_sum > 0 else np.ones(body.E, dtype=np.float32) / body.E

    body_m = np.sum(body.body_el[row])
    if body_m <= 0:
        lim_el = int(np.argmax(t_norm))
        return LiebigDeficit(
            limiting_fraction=0.0,
            deficit=1.0,
            limiting_element=lim_el,
            ratios=np.zeros_like(t_norm),
        )

    f = body.body_el[row] / body_m
    essential_mask = t_norm > 1e-6

    ratios = np.ones_like(t_norm)
    ratios[essential_mask] = f[essential_mask] / t_norm[essential_mask]

    ess_indices = np.where(essential_mask)[0]
    min_idx_in_ess = int(np.argmin(ratios[essential_mask]))
    limiting_el = int(ess_indices[min_idx_in_ess])
    min_ratio = float(ratios[limiting_el])

    limiting_fraction = float(np.clip(min_ratio, 0.0, 1.0))
    deficit = float(np.clip(1.0 - limiting_fraction, 0.0, 1.0))

    return LiebigDeficit(
        limiting_fraction=limiting_fraction,
        deficit=deficit,
        limiting_element=limiting_el,
        ratios=ratios,
    )


def death_mask(body: Body, rows: int | list[int] | np.ndarray | slice | None = None) -> np.ndarray | bool:
    """Check if integrity has fallen below the fatal threshold (< 0.2).

    Parameters:
        body: Body instance.
        rows: Optional row index or collection of row indices.

    Returns:
        Boolean array or bool indicating death from structural failure.
    """
    if rows is None:
        return body.integrity < 0.2
    if isinstance(rows, (int, np.integer)):
        return bool(body.integrity[int(rows)] < 0.2)
    return body.integrity[rows] < 0.2
