"""Constructivist object model: plants, minerals, and bodies as physical mechanisms.

No species tables, no hardcoded biome/building archetypes, no Earth-only formulas.
Every visible form is derived from physical state (mass, composition, compound
properties, light, gravity) and every human-readable label is a post-hoc readout
of the resulting geometry and mechanics.

Physics & Assumptions
---------------------
1. Producer size spectrum (West-Brown-Enquist / Enquist & Niklas 2001, Nature 410:655):
   Individual number density follows n(m) proportional to m^(-11/8), normalized
   to cell/patch producer biomass M, with upper bound m_max from expected 1
   individual >= m_max in the cell/patch and # observer: lower bound m_min
   where Greenhill buckling height h_max(m_min) = 0.01 m (render resolution).
   Individuals above the # observer: record budget (300 per patch) are emitted
   as discrete records; smaller individuals are aggregated into `ground_cover`.

2. Self-supporting height limit (Greenhill 1881 elastic buckling):
   For a vertical column of density rho, Young's modulus E, and radius r under
   gravity g, Euler buckling under self-weight occurs at:
       h_crit = C_GH * (E * r^2 / (rho * g))^(1/3)
   where C_GH = (7.837 / 4)^(1/3) ~= 1.251 for a uniform cylinder
   (Greenhill, Proc. Camb. Phil. Soc. 4:65-73, 1881).
   Using stem mass m_stem = f_stem * m = rho * pi * r^2 * h, eliminating r^2
   yields the mass-constrained buckling height:
       h_max = ((C_GH^3 * f_stem / pi) * (E * m / (rho^2 * g)))^(1/4).
   Notice: h_max ~ g^(-1/4), E^(1/4), m^(1/4), rho^(-1/2).
   Working height maintains a buckling safety factor S_F = 2 (h = 0.5 * h_max;
   McMahon 1973, Science 179:1201; Niklas 1994, Plant Biomechanics).

3. Compound property fallback (when explicit SI E or rho are absent):
   Thermobox `chem.properties(cid)` provides normalized [0, 1] descriptors
   (P_DENSITY, P_HARDNESS, P_STABILITY, P_ENERGY_YIELD, P_THRESHOLD, ...).
   When a caller supplies `props` without explicit `youngs_modulus_Pa` or
   `density_kg_m3`, we map:
       rho_kg_m3 = 250.0 + 2250.0 * density_01        (organic tissue to silicate)
       E_Pa      = 1.0e6 * exp(9.21 * hardness_01 + 1.5 * stability_01)
   which spans ~1 MPa (soft gel) to ~45 GPa (silicate/lignified structure)
   and is strictly monotonic in hardness and stability.

4. Optical color from molecular descriptors (no chlorophyll hardcoding):
   Absorption band proxy is derived from energy_yield, threshold, and stability;
   reflected RGB is the complementary hue modulated by hardness and toxicity.
"""
from __future__ import annotations

import colorsys
import hashlib
import math
from typing import Any, Callable, Mapping, Sequence

from .contracts import (
    G_CARRY,
    G_SPEED,
    G_STRENGTH,
    P_DEFENSE,
    P_DENSITY,
    P_ENERGY_YIELD,
    P_HARDNESS,
    P_NUTRITION,
    P_POWER,
    P_RETENTION,
    P_STABILITY,
    P_THRESHOLD,
    P_TOXICITY,
)
from .materials import element_structural_weight, material_properties
from .optics import compound_rgb, producer_rgb
from .planet_gen import load_real_elements

_MASK64 = 0xFFFFFFFFFFFFFFFF
# Greenhill (1881) buckling constant cubed: 7.837 / 4 for uniform cylinder I/A = r^2/4.
_GREENHILL_C3 = 7.837 / 4.0
_MIN_GRAVITY = 0.05  # m/s^2 floor to prevent division by zero in microgravity


# ---------------------------------------------------------------------------
# Stateless SplitMix64 deterministic PRNG
# ---------------------------------------------------------------------------

def _splitmix64(x: int) -> int:
    z = (int(x) + 0x9E3779B97F4A7C15) & _MASK64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK64
    return (z ^ (z >> 31)) & _MASK64


def _mix_seed(*parts: int | str) -> int:
    state = 0x243F6A8885A308D3
    for part in parts:
        if isinstance(part, str):
            val = int.from_bytes(
                hashlib.blake2b(part.encode("utf-8"), digest_size=8).digest(),
                "little",
            )
        else:
            val = int(part) & _MASK64
        state = _splitmix64(state ^ val)
    return state


def _unit_float(seed: int, stream: int) -> float:
    bits = _splitmix64(seed ^ _splitmix64(stream)) >> 11
    return bits / float(1 << 53)


def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else (hi if x > hi else x)


# ---------------------------------------------------------------------------
# Property extraction (supports dict, callable chem.properties, or None)
# ---------------------------------------------------------------------------

def _extract_prop_dict(cid: Any, props: Any) -> dict[str, float]:
    """Normalize compound properties into a plain float dict.

    Supports:
    - `props` as a mapping `{cid: vec_or_dict}` (checks `cid`, `str(cid)`, `int(cid)`)
    - `props` as a callable `props(cid) -> vec_or_dict`
    - `props` as `None` (returns neutral physical defaults)
    """
    raw = None
    if callable(props):
        try:
            raw = props(cid)
        except Exception:
            raw = None
    elif isinstance(props, Mapping):
        if cid in props:
            raw = props[cid]
        elif str(cid) in props:
            raw = props[str(cid)]
        else:
            try:
                icid = int(cid)
                if icid in props:
                    raw = props[icid]
            except (TypeError, ValueError):
                pass

    out = {
        "energy_yield": 0.3,
        "toxicity": 0.1,
        "nutrition": 0.3,
        "density": 0.45,
        "hardness": 0.40,
        "stability": 0.50,
        "threshold": 0.40,
        "retention": 0.40,
        "power": 0.35,
        "defense": 0.30,
        "youngs_modulus_Pa": -1.0,
        "density_kg_m3": -1.0,
    }

    if raw is None:
        return out

    if isinstance(raw, Mapping):
        for k in list(out.keys()):
            if k in raw and raw[k] is not None:
                out[k] = float(raw[k])
        return out

    # Sequence / numpy array indexed by contracts.P_*
    try:
        seq = [float(v) for v in raw]
        if len(seq) >= 10:
            out["energy_yield"] = _clamp(seq[P_ENERGY_YIELD], 0.0, 5.0)
            out["toxicity"] = _clamp(seq[P_TOXICITY], 0.0, 1.0)
            out["nutrition"] = _clamp(seq[P_NUTRITION], 0.0, 1.0)
            out["density"] = _clamp(seq[P_DENSITY], 0.0, 1.0)
            out["hardness"] = _clamp(seq[P_HARDNESS], 0.0, 1.0)
            out["stability"] = _clamp(seq[P_STABILITY], 0.0, 1.0)
            out["threshold"] = _clamp(seq[P_THRESHOLD], 0.0, 1.0)
            out["retention"] = _clamp(seq[P_RETENTION], 0.0, 1.0)
            out["power"] = _clamp(seq[P_POWER], 0.0, 1.0)
            out["defense"] = _clamp(seq[P_DEFENSE], 0.0, 1.0)
    except TypeError:
        pass
    return out


def _blend_tissue_props(
    tissue: Mapping[Any, float],
    props: Any,
    chem: Any = None,
) -> tuple[dict[str, float], dict[str, float]]:
    """Normalize tissue fractions and compute mass-weighted mean physical properties.

    When `chem` (or `props.__self__` from `chem.properties`) is available, SI
    `density_kg_m3`, `youngs_modulus_Pa`, and `structural_fraction` are taken
    directly from `thermobox.materials.material_properties(chem, cid)`.
    """
    if chem is None:
        chem = getattr(props, "__self__", None)

    cleaned: dict[str, float] = {}
    total = 0.0
    for cid, frac in tissue.items():
        f = float(frac)
        if math.isfinite(f) and f > 0.0:
            key = str(cid)
            cleaned[key] = cleaned.get(key, 0.0) + f
            total += f

    if total <= 0.0:
        cleaned = {"0": 1.0}
        total = 1.0

    norm_comp = {k: v / total for k, v in cleaned.items()}

    keys = (
        "energy_yield", "toxicity", "nutrition", "density", "hardness",
        "stability", "threshold", "retention", "power", "defense",
    )
    blended = {k: 0.0 for k in keys}
    e_pa_sum = 0.0
    e_pa_weight = 0.0
    rho_sum = 0.0
    rho_weight = 0.0
    struct_sum = 0.0
    struct_weight = 0.0

    for cid_str, w in norm_comp.items():
        lookup_key: Any = cid_str
        try:
            lookup_key = int(cid_str)
        except ValueError:
            pass
        p = _extract_prop_dict(lookup_key, props)
        if chem is not None and isinstance(lookup_key, int):
            try:
                mat = material_properties(chem, lookup_key)
                if p["youngs_modulus_Pa"] <= 0.0:
                    p["youngs_modulus_Pa"] = float(mat["youngs_modulus_Pa"])
                if p["density_kg_m3"] <= 0.0:
                    p["density_kg_m3"] = float(mat["density_kg_m3"])
                struct_sum += w * float(mat["structural_fraction"])
                struct_weight += w
            except Exception:
                pass
        for k in keys:
            blended[k] += w * p[k]
        if p["youngs_modulus_Pa"] > 0.0:
            e_pa_sum += w * p["youngs_modulus_Pa"]
            e_pa_weight += w
        if p["density_kg_m3"] > 0.0:
            rho_sum += w * p["density_kg_m3"]
            rho_weight += w

    if rho_weight > 0.0:
        blended["density_kg_m3"] = rho_sum / rho_weight
    else:
        blended["density_kg_m3"] = 250.0 + 2250.0 * _clamp(blended["density"], 0.0, 1.0)

    if e_pa_weight > 0.0:
        blended["youngs_modulus_Pa"] = e_pa_sum / e_pa_weight
    else:
        h_n = _clamp(blended["hardness"], 0.0, 1.0)
        s_n = _clamp(blended["stability"], 0.0, 1.0)
        blended["youngs_modulus_Pa"] = 1.0e6 * math.exp(9.21 * h_n + 1.5 * s_n)

    blended["structural_fraction"] = (
        struct_sum / struct_weight if struct_weight > 0.0 else _clamp(blended["hardness"], 0.0, 1.0)
    )
    return norm_comp, blended


def _derive_color_rgb(p: Mapping[str, float], seed: int = 0) -> list[float]:
    """Derive surface RGB from optical absorption proxy (energy_yield, threshold, stability, toxicity).

    No hardcoded chlorophyll green: complementary hue shifts continuously with
    molecular electronic/bond descriptors.
    """
    e_y = _clamp(p.get("energy_yield", 0.3), 0.0, 2.0) / 2.0
    thresh = _clamp(p.get("threshold", 0.4), 0.0, 1.0)
    stab = _clamp(p.get("stability", 0.5), 0.0, 1.0)
    tox = _clamp(p.get("toxicity", 0.1), 0.0, 1.0)
    hard = _clamp(p.get("hardness", 0.4), 0.0, 1.0)

    # Absorption peak proxy -> reflected complementary hue in [0, 1)
    absorb_band = (0.45 * e_y + 0.35 * thresh + 0.20 * stab) % 1.0
    hue = (absorb_band + 0.5 + 0.04 * (_unit_float(seed, 7) - 0.5)) % 1.0
    sat = _clamp(0.32 + 0.45 * (1.0 - 0.5 * hard) + 0.18 * tox, 0.15, 0.92)
    val = _clamp(0.42 + 0.38 * (1.0 - 0.35 * p.get("density", 0.4)) - 0.12 * tox, 0.22, 0.90)
    r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
    return [round(r, 4), round(g, 4), round(b, 4)]


# ---------------------------------------------------------------------------
# 1. Producer Individuals & WBE Size Spectrum
# ---------------------------------------------------------------------------

_WBE_ALPHA = 11.0 / 8.0          # Enquist & Niklas 2001 (Nature 410:655) size spectrum exponent
_WBE_BETA = 1.0 / (_WBE_ALPHA - 1.0)  # 8/3 quantile mass exponent m_k ~ (k + 1)^(-8/3)
_BUCKLING_SAFETY_FACTOR = 2.0    # McMahon 1973 / Niklas 1994 buckling safety factor S_F = 2
_OBS_MIN_HEIGHT_M = 0.01         # observer: minimum individual height (m) for render resolution
_OBS_MAX_PRODUCER_RECORDS = 300  # observer: per-patch discrete producer record budget


def _solve_wbe_m_max(
    total_mass: float,
    m_min: float,
    n_disc_cap: int,
) -> float:
    """Solve S_B * m_max - (3/5) * m_min^(5/8) * m_max^(3/8) = total_mass for m_max."""
    disc_sum = sum((k + 1.0) ** (-_WBE_BETA) for k in range(n_disc_cap))
    s_b = disc_sum + 0.6 * (float(n_disc_cap) ** (-5.0 / 3.0))
    m_max = max(m_min, total_mass / s_b)
    c_tail = 0.6 * (m_min ** 0.625)
    for _ in range(12):
        f_val = s_b * m_max - c_tail * (m_max ** 0.375) - total_mass
        df_val = s_b - 0.375 * c_tail * (m_max ** (-0.625))
        if df_val <= 1e-18:
            break
        step = f_val / df_val
        m_max = max(m_min, m_max - step)
        if abs(step) <= 1e-14 * max(1.0, m_max):
            break
    return m_max


def _build_producer_record(
    m_kg: float,
    *,
    k: int,
    cx: int,
    cy: int,
    cell_seed: int,
    norm_comp: dict[str, float],
    base_color_rgb: list[float],
    rho: float,
    e_mod: float,
    g: float,
    light_val: float,
    f_stem: float,
    k_gh: float,
    stretch: float,
    r_stem_min: float,
) -> dict[str, Any]:
    ind_seed = _mix_seed(cell_seed, "ind", k)
    h_max = k_gh * (m_kg ** 0.25)
    height_m = max(1e-4, h_max * stretch)

    m_stem = m_kg * f_stem
    stem_radius_m = max(1e-4, math.sqrt(m_stem / (rho * math.pi * height_m)))

    m_crown = m_kg * (1.0 - f_stem)
    # Canopy porosity assumption (~8% solid packing density; no universal physical law)
    crown_bulk_rho = max(10.0, 0.08 * rho)
    crown_vol = m_crown / crown_bulk_rho
    crown_radius_m = max(stem_radius_m * 1.2, (3.0 * crown_vol / (4.0 * math.pi)) ** (1.0 / 3.0))

    # da Vinci / WBE area-preserving branching orders from trunk to terminal twig at m_min
    branching = max(0, int(round(math.log2(max(1.0, stem_radius_m / max(1e-6, r_stem_min))))))

    pos_local = [
        round(_unit_float(ind_seed, 1), 6),
        round(_unit_float(ind_seed, 2), 6),
    ]
    label = _classify_producer_label(height_m, stem_radius_m, branching, crown_radius_m)
    return {
        "id": f"prod:{cx}:{cy}:{k}",
        "kind": "producer",
        "mass_kg": float(m_kg),
        "composition": dict(norm_comp),
        "height_m": float(height_m),
        "height_limit_m": float(h_max),
        "stem_radius_m": float(stem_radius_m),
        "branching": branching,
        "crown_radius_m": float(crown_radius_m),
        "density_kg_m3": float(rho),
        "youngs_modulus_Pa": float(e_mod),
        "gravity_m_s2": float(g),
        "light": float(light_val),
        "color_rgb": list(base_color_rgb),
        "pos_local": pos_local,
        "label": label,
    }


def producer_spectrum(
    cell_bio_mass_kg: float,
    tissue: Mapping[Any, float],
    props: Any,
    light: float,
    gravity_m_s2: float,
    seed: int,
    cx: int,
    cy: int,
    *,
    chem: Any = None,
    T_eff_K: float = 5772.0,
    max_records: int | None = _OBS_MAX_PRODUCER_RECORDS,
    area_m2: float = 1.0,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Partition producer biomass via WBE n(m) ~ m^(-11/8) into discrete records + ground_cover.

    Returns ``(records, ground_cover)`` where ``ground_cover`` is ``None`` if all
    individuals fit within ``max_records`` (or ``max_records is None``).
    When ``ground_cover`` is present, ``sum(r['mass_kg'] for r in records) +
    ground_cover['mass_kg_m2'] * area_m2 == cell_bio_mass_kg`` within 1e-9 rel.
    """
    total_mass = float(cell_bio_mass_kg)
    if not math.isfinite(total_mass) or total_mass < 0.0:
        raise ValueError("cell_bio_mass_kg must be finite and non-negative")
    if total_mass <= 1e-12:
        return [], None

    if chem is None:
        chem = getattr(props, "__self__", None)

    g = max(_MIN_GRAVITY, float(gravity_m_s2))
    light_val = max(0.0, float(light))
    area = max(1e-12, float(area_m2))
    cell_seed = _mix_seed("thermobox_prod_v1", int(seed), int(cx), int(cy))
    norm_comp, p = _blend_tissue_props(tissue or {}, props, chem=chem)

    rho = float(p["density_kg_m3"])
    e_mod = float(p["youngs_modulus_Pa"])
    hardness = _clamp(float(p["hardness"]), 0.0, 1.0)
    struct_frac = float(p.get("structural_fraction", hardness))

    # Stem mass fraction directly from tissue structural_fraction (clamped to keep non-zero stem & crown)
    f_stem = _clamp(struct_frac, 0.05, 0.95)
    base_color_rgb = (
        producer_rgb(norm_comp, chem=chem, T_eff_K=T_eff_K)
        if chem is not None
        else _derive_color_rgb(p, cell_seed)
    )

    k_gh = ((_GREENHILL_C3 * f_stem / math.pi) * (e_mod / (rho * rho * g))) ** 0.25
    stretch = 1.0 / _BUCKLING_SAFETY_FACTOR
    # observer: minimum resolved plant mass where Greenhill h_max = 0.01 m
    m_min = (_OBS_MIN_HEIGHT_M / k_gh) ** 4
    h_min = max(1e-4, _OBS_MIN_HEIGHT_M * stretch)
    r_stem_min = max(1e-5, math.sqrt((m_min * f_stem) / (rho * math.pi * h_min)))
    crown_bulk_rho = max(10.0, 0.08 * rho)
    k_stem = math.sqrt(f_stem / (rho * math.pi * stretch * k_gh))
    k_crown = (3.0 * (1.0 - f_stem) / (4.0 * math.pi * crown_bulk_rho)) ** (1.0 / 3.0)

    # Edge case: total biomass is below a single 0.01 m individual
    if total_mass <= m_min:
        if max_records is None:
            rec = _build_producer_record(
                total_mass,
                k=0, cx=cx, cy=cy, cell_seed=cell_seed, norm_comp=norm_comp,
                base_color_rgb=base_color_rgb, rho=rho, e_mod=e_mod, g=g,
                light_val=light_val, f_stem=f_stem, k_gh=k_gh, stretch=stretch,
                r_stem_min=r_stem_min,
            )
            return [rec], None
        h_single = max(1e-4, k_gh * (total_mass ** 0.25) * stretch)
        r_s = max(1e-4, k_stem * (total_mass ** 0.375))
        r_c = max(r_s * 1.2, k_crown * (total_mass ** (1.0 / 3.0)))
        gc = {
            "count_per_m2": 1.0 / area,
            "mass_kg_m2": total_mass / area,
            "height_mean_m": float(h_single),
            "height_max_m": float(h_single),
            "stem_radius_m": float(r_s),
            "crown_radius_m": float(r_c),
            "color_rgb": list(base_color_rgb),
            "seed": int(cell_seed & 0x7FFFFFFF),
        }
        return [], gc

    budget = int(max_records) if max_records is not None else 10_000
    m_max_tail = _solve_wbe_m_max(total_mass, m_min, budget)
    n_tot_est = (m_max_tail / m_min) ** 0.375

    if max_records is not None and n_tot_est > budget:
        # Top `budget` individuals as discrete records; [m_min, m_cut] as ground_cover
        n_disc = budget
        masses = [m_max_tail * ((k + 1.0) ** (-_WBE_BETA)) for k in range(n_disc)]
        m_cut = m_max_tail * (float(n_disc) ** (-_WBE_BETA))
        m_disc_sum = sum(masses)
        m_tail = total_mass - m_disc_sum
        if m_tail < 0.0:
            # Numerical guard if boundary is tight
            masses[0] += m_tail
            m_tail = 0.0

        records = [
            _build_producer_record(
                m_kg,
                k=k, cx=cx, cy=cy, cell_seed=cell_seed, norm_comp=norm_comp,
                base_color_rgb=base_color_rgb, rho=rho, e_mod=e_mod, g=g,
                light_val=light_val, f_stem=f_stem, k_gh=k_gh, stretch=stretch,
                r_stem_min=r_stem_min,
            )
            for k, m_kg in enumerate(masses)
        ]

        n_tail = max(0.0, (m_max_tail / m_min) ** 0.375 - float(n_disc))
        if m_tail > 0.0 and n_tail > 0.0 and m_cut > m_min:
            u_min = m_min ** (-0.125)
            u_cut = m_cut ** (-0.125)
            mean_m_1_4 = 3.0 / (u_min * u_min + u_min * u_cut + u_cut * u_cut)
            denom_3_8 = (m_min ** (-0.375)) - (m_cut ** (-0.375))
            mean_m_3_8 = 0.375 * math.log(m_cut / m_min) / max(1e-30, denom_3_8)
            v_min = m_min ** (-1.0 / 24.0)
            v_cut = m_cut ** (-1.0 / 24.0)
            mean_m_1_3 = 9.0 * (v_min - v_cut) / max(1e-30, denom_3_8)

            h_mean = max(1e-4, stretch * k_gh * mean_m_1_4)
            h_max_gc = max(h_mean, stretch * k_gh * (m_cut ** 0.25))
            r_stem_mean = max(1e-4, k_stem * mean_m_3_8)
            r_crown_mean = max(r_stem_mean * 1.2, k_crown * mean_m_1_3)
            gc = {
                "count_per_m2": float(n_tail / area),
                "mass_kg_m2": float(m_tail / area),
                "height_mean_m": float(h_mean),
                "height_max_m": float(h_max_gc),
                "stem_radius_m": float(r_stem_mean),
                "crown_radius_m": float(r_crown_mean),
                "color_rgb": list(base_color_rgb),
                "seed": int(cell_seed & 0x7FFFFFFF),
            }
        else:
            gc = None
        return records, gc

    # All individuals fit within budget (or max_records is None): no ground_cover tail
    n_disc = max(1, min(budget, int(math.floor(n_tot_est))))
    for _ in range(3):
        disc_sum = sum((k + 1.0) ** (-_WBE_BETA) for k in range(n_disc))
        m_max_disc = total_mass / disc_sum
        n_new = max(1, min(budget, int(math.floor((m_max_disc / m_min) ** 0.375))))
        if n_new == n_disc:
            break
        n_disc = n_new
    disc_sum = sum((k + 1.0) ** (-_WBE_BETA) for k in range(n_disc))
    m_max_disc = total_mass / disc_sum
    masses = [m_max_disc * ((k + 1.0) ** (-_WBE_BETA)) for k in range(n_disc)]
    masses[0] += total_mass - sum(masses)

    records = [
        _build_producer_record(
            m_kg,
            k=k, cx=cx, cy=cy, cell_seed=cell_seed, norm_comp=norm_comp,
            base_color_rgb=base_color_rgb, rho=rho, e_mod=e_mod, g=g,
            light_val=light_val, f_stem=f_stem, k_gh=k_gh, stretch=stretch,
            r_stem_min=r_stem_min,
        )
        for k, m_kg in enumerate(masses)
    ]
    return records, None


def producer_individuals(
    cell_bio_mass_kg: float,
    tissue: Mapping[Any, float],
    props: Any,
    light: float,
    gravity_m_s2: float,
    seed: int,
    cx: int,
    cy: int,
    *,
    chem: Any = None,
    T_eff_K: float = 5772.0,
    max_records: int | None = None,
) -> list[dict[str, Any]]:
    """Partition cell producer biomass into physical individuals via WBE size spectrum.

    Parameters
    ----------
    cell_bio_mass_kg : float
        Total producer biomass in the cell (kg). Must be >= 0.
    tissue : Mapping[cid, float]
        Tissue compound composition (cid -> mass fraction).
    props : Mapping | Callable | None
        Compound properties (e.g. `chem.properties` or `{cid: vec/dict}`).
    light : float
        Normalized photosynthetically active irradiance (e.g. 0..2, 1.0 = Earth noon).
    gravity_m_s2 : float
        Surface gravitational acceleration (m/s^2).
    seed : int
        World/chunk deterministic seed.
    cx, cy : int
        Cell coordinates.
    max_records : int | None
        Optional # observer: cap on discrete records returned. When None, returns
        all discrete individuals down to m_min (or up to internal cap) so that
        sum(mass_kg) == cell_bio_mass_kg.

    Returns
    -------
    list[dict]
        Deterministic list of producer mechanism records.
    """
    records, _ = producer_spectrum(
        cell_bio_mass_kg,
        tissue,
        props,
        light,
        gravity_m_s2,
        seed,
        cx,
        cy,
        chem=chem,
        T_eff_K=T_eff_K,
        max_records=max_records,
        area_m2=1.0,
    )
    return records


def _classify_producer_label(height_m: float, stem_radius_m: float, branching: int, crown_radius_m: float) -> str:
    """Derive display label purely from resulting physical geometry."""
    if height_m < 0.15:
        return "mat"
    if height_m < 0.8 and stem_radius_m < 0.025 and branching <= 1:
        return "herb"
    if height_m < 2.5 and branching >= 2:
        return "shrub"
    if height_m >= 2.5 and branching >= 1:
        return "tree"
    return "stalk"


# ---------------------------------------------------------------------------
# 2. Mineral Pieces
# ---------------------------------------------------------------------------

def mineral_pieces(
    stock_by_cid_kg: Mapping[Any, float],
    props: Any,
    seed: int,
    cx: int,
    cy: int,
    *,
    chem: Any = None,
    T_eff_K: float = 5772.0,
) -> list[dict[str, Any]]:
    """Partition cell mineral stock into physical rock/crystal pieces.

    Mass is conserved exactly: sum(piece['mass_kg']) == sum(stock_by_cid_kg.values()).
    """
    if not stock_by_cid_kg:
        return []
    if chem is None:
        chem = getattr(props, "__self__", None)

    valid_items: list[tuple[Any, float]] = []
    for cid, qty in stock_by_cid_kg.items():
        q = float(qty)
        if not math.isfinite(q) or q < 0.0:
            raise ValueError("mineral stock mass must be finite and non-negative")
        if q > 1e-12:
            valid_items.append((cid, q))

    if not valid_items:
        return []

    cell_seed = _mix_seed("thermobox_min_v1", int(seed), int(cx), int(cy))
    records: list[dict[str, Any]] = []
    idx = 0

    for cid, cid_mass in valid_items:
        p = _extract_prop_dict(cid, props)
        if chem is not None:
            try:
                mat = material_properties(chem, int(cid))
                if p["density_kg_m3"] <= 0.0:
                    p["density_kg_m3"] = float(mat["density_kg_m3"])
            except Exception:
                pass
        rho = p["density_kg_m3"] if p["density_kg_m3"] > 0.0 else (1200.0 + 3300.0 * p["density"])
        hardness = _clamp(p["hardness"], 0.0, 1.0)
        stability = _clamp(p["stability"], 0.0, 1.0)
        thresh = _clamp(p["threshold"], 0.0, 1.0)

        cid_seed = _mix_seed(cell_seed, "cid", str(cid))
        n_pieces = max(1, int(round(1.0 + 1.8 * math.log1p(cid_mass))))

        raw_w = [((k + 1.0) ** (-1.35)) * (0.7 + 0.6 * _unit_float(cid_seed, 50 + k)) for k in range(n_pieces)]
        w_sum = sum(raw_w)
        masses = [cid_mass * (w / w_sum) for w in raw_w]
        masses[0] += cid_mass - sum(masses)

        cleavage, axes = _derive_cleavage(hardness, stability, thresh, cid_seed)
        if chem is not None:
            try:
                color_rgb = compound_rgb(int(cid), chem=chem, T_eff_K=T_eff_K)
            except Exception:
                color_rgb = _derive_color_rgb(p, cid_seed)
        else:
            color_rgb = _derive_color_rgb(p, cid_seed)

        for k, m_kg in enumerate(masses):
            p_seed = _mix_seed(cid_seed, "piece", k)
            vol_m3 = m_kg / rho
            size_m = (6.0 * vol_m3 / math.pi) ** (1.0 / 3.0)
            pos_local = [
                round(_unit_float(p_seed, 1), 6),
                round(_unit_float(p_seed, 2), 6),
            ]
            label = _classify_mineral_label(size_m, hardness, cleavage)
            records.append({
                "id": f"min:{cx}:{cy}:{idx}",
                "kind": "mineral",
                "cid": cid,
                "mass_kg": float(m_kg),
                "density_kg_m3": float(rho),
                "size_m": float(size_m),
                "hardness": float(hardness),
                "cleavage": cleavage,
                "cleavage_axes": axes,
                "color_rgb": color_rgb,
                "pos_local": pos_local,
                "label": label,
            })
            idx += 1

    return records


def _derive_cleavage(hardness: float, stability: float, threshold: float, seed: int) -> tuple[str, list[float]]:
    """Derive fracture habit & axial anisotropy from hardness, stability, and bond threshold."""
    if hardness >= 0.72 and stability >= 0.60:
        habit = "prismatic"
        axes = [0.65, 1.65, 0.65]
    elif hardness >= 0.65 and threshold >= 0.55:
        habit = "conchoidal"
        axes = [1.15, 0.90, 1.05]
    elif stability >= 0.55 and threshold < 0.45:
        habit = "tabular"
        axes = [1.35, 0.55, 1.25]
    elif hardness >= 0.40:
        habit = "cubic"
        axes = [1.0, 1.0, 1.0]
    else:
        habit = "granular"
        axes = [1.15, 0.75, 1.15]
    # Slight deterministic perturbation
    axes = [round(a * (0.92 + 0.16 * _unit_float(seed, 20 + i)), 4) for i, a in enumerate(axes)]
    return habit, axes


def _classify_mineral_label(size_m: float, hardness: float, cleavage: str) -> str:
    if cleavage == "prismatic" and hardness >= 0.7:
        return "crystal" if size_m < 1.0 else "spire"
    if size_m < 0.15:
        return "pebble"
    if size_m < 0.65:
        return "cobble"
    return "boulder"


# ---------------------------------------------------------------------------
# 3. Organism Body Shape (no spacesuit)
# ---------------------------------------------------------------------------

def _real_symbol_structural_weight(sym: str) -> float:
    """Derive structural weight [0, 1] for symbol from real_elements.json bond enthalpies & valence."""
    data = load_real_elements()
    elems = {e["symbol"]: e for e in data["elements"]}
    info = elems.get(str(sym))
    if info is None:
        return 0.0
    val = int(info.get("valence", 1))
    if val < 2:
        return 0.0
    bonds = data["bonds_kJ_per_mol"]
    key = f"{sym}-{sym} 1"
    e_self = float(bonds.get(key, 250.0))
    return _clamp(((val - 1) / 3.0) * min(1.2, e_self / 350.0), 0.0, 1.0)


def body_shape(
    body_elements_kg: Mapping[Any, float] | Sequence[float],
    genome: Sequence[int | float] | None = None,
    *,
    chem: Any = None,
    T_eff_K: float = 5772.0,
) -> dict[str, Any]:
    """Derive physical body geometry from elemental mass & optional genome.

    Structural fraction is derived from element valence & bond enthalpy (no hardcoded
    symbol set). No spacesuit/exosuit archetypes.
    """
    if isinstance(body_elements_kg, Mapping):
        total_kg = 0.0
        struct_kg = 0.0
        for sym, val in body_elements_kg.items():
            m = float(val)
            if not math.isfinite(m) or m < 0.0:
                raise ValueError("element mass must be finite and non-negative")
            total_kg += m
            if chem is not None and isinstance(sym, int):
                struct_kg += m * element_structural_weight(chem, sym)
            elif chem is not None and isinstance(sym, str) and getattr(chem, "element_symbols", None):
                try:
                    e_idx = list(chem.element_symbols).index(sym)
                    struct_kg += m * element_structural_weight(chem, e_idx)
                except ValueError:
                    struct_kg += m * _real_symbol_structural_weight(sym)
            elif isinstance(sym, str):
                struct_kg += m * _real_symbol_structural_weight(sym)
            else:
                struct_kg += m * 0.45
    else:
        arr = [float(v) for v in body_elements_kg]
        if any((not math.isfinite(v) or v < 0.0) for v in arr):
            raise ValueError("element mass must be finite and non-negative")
        total_kg = sum(arr)
        if chem is not None:
            struct_kg = sum(v * element_structural_weight(chem, i) for i, v in enumerate(arr))
        else:
            n = max(1, len(arr))
            struct_kg = sum(v * (0.25 + 0.5 * (i / max(1, n - 1))) for i, v in enumerate(arr))

    total_kg = max(1e-4, total_kg)
    structural_fraction = _clamp(struct_kg / total_kg, 0.05, 0.95)

    # Genome modulations (normalized 0..1 from uint8 0..255)
    g_str = 0.5
    g_spd = 0.5
    g_car = 0.5
    if genome is not None and len(genome) > G_CARRY:
        g_str = _clamp(float(genome[G_STRENGTH]) / 255.0, 0.0, 1.0)
        g_spd = _clamp(float(genome[G_SPEED]) / 255.0, 0.0, 1.0)
        g_car = _clamp(float(genome[G_CARRY]) / 255.0, 0.0, 1.0)

    # Effective body density ~ 950..1350 kg/m^3 rising with structural fraction
    rho_body = 950.0 + 400.0 * structural_fraction
    vol_m3 = total_kg / rho_body
    char_len = vol_m3 ** (1.0 / 3.0)  # ~0.41 m for 68 kg

    # Slenderness increases with structural_fraction & speed; bulk increases with carry/low-struct
    slenderness = 3.2 + 1.8 * structural_fraction + 0.6 * g_spd - 0.5 * g_car
    height_m = max(0.25, char_len * (slenderness ** (2.0 / 3.0)))
    width_m = max(0.10, char_len * (slenderness ** (-1.0 / 3.0)) * (0.85 + 0.35 * g_str))

    # Support count derived from mass-to-structural-capacity ratio:
    # Heavy or low-structural bodies distribute load across 4 or 6 supports;
    # lighter/stiffer bodies balance on 2 supports.
    load_index = (total_kg / 70.0) ** 0.35 / (0.4 + structural_fraction + 0.2 * g_str)
    if load_index < 1.15:
        n_supports = 2
    elif load_index < 1.85:
        n_supports = 4
    else:
        n_supports = 6

    limb_length_m = height_m * (0.42 if n_supports == 2 else 0.34)
    torso_height_m = height_m * (0.42 if n_supports == 2 else 0.50)
    torso_radius_m = width_m * 0.45
    limb_radius_m = torso_radius_m * (0.34 if n_supports == 2 else 0.26)

    # Color from band-gap optics of structural tissue under host starlight (no suit palette)
    body_eg = max(1.4, 4.0 - 2.1 * structural_fraction - 0.3 * g_str)
    r, g_c, b = compound_rgb(0, T_eff_K=T_eff_K, band_gap_eV=body_eg)

    label = "biped_organism" if n_supports == 2 else ("quad_organism" if n_supports == 4 else "multi_organism")
    return {
        "kind": "body",
        "mass_kg": float(total_kg),
        "structural_fraction": float(structural_fraction),
        "height_m": float(height_m),
        "width_m": float(width_m),
        "n_supports": int(n_supports),
        "limb_length_m": float(limb_length_m),
        "limb_radius_m": float(limb_radius_m),
        "torso_height_m": float(torso_height_m),
        "torso_radius_m": float(torso_radius_m),
        "color_rgb": [round(r, 4), round(g_c, 4), round(b, 4)],
        "label": label,
    }


# ---------------------------------------------------------------------------
# 4. Derived Labels & Causal Explanations
# ---------------------------------------------------------------------------

_LABEL_RU: dict[str, str] = {
    "mat": "покров / мох",
    "herb": "трава",
    "shrub": "кустарник",
    "tree": "дерево",
    "stalk": "стебель",
    "pebble": "галька",
    "cobble": "булыжник",
    "boulder": "валун",
    "crystal": "кристалл",
    "spire": "кристаллический шпиль",
    "biped_organism": "двуопорный организм",
    "quad_organism": "четырёхопорный организм",
    "multi_organism": "многоопорный организм",
}


def describe_entity(record: Mapping[str, Any]) -> dict[str, Any]:
    """Derive English/Russian display labels and numerical causal reasons from a mechanism record."""
    kind = str(record.get("kind", "unknown"))
    label_en = str(record.get("label", kind))
    label_ru = _LABEL_RU.get(label_en, label_en)
    why: list[str] = []

    if kind == "producer":
        h = float(record.get("height_m", 0.0))
        h_lim = float(record.get("height_limit_m", h))
        r = float(record.get("stem_radius_m", 0.0))
        br = int(record.get("branching", 0))
        m = float(record.get("mass_kg", 0.0))
        g = float(record.get("gravity_m_s2", 9.81))
        e_mpa = float(record.get("youngs_modulus_Pa", 0.0)) / 1e6
        why.append(f"mass={m:.3g} kg, g={g:.2f} m/s^2, E={e_mpa:.2f} MPa")
        why.append(f"height={h:.2f} m (Greenhill buckling limit {h_lim:.2f} m)")
        why.append(f"stem_radius={r:.3f} m, branching={br}, crown_r={float(record.get('crown_radius_m', 0.0)):.2f} m")
    elif kind == "mineral":
        m = float(record.get("mass_kg", 0.0))
        sz = float(record.get("size_m", 0.0))
        hd = float(record.get("hardness", 0.0))
        rho = float(record.get("density_kg_m3", 0.0))
        cl = str(record.get("cleavage", "granular"))
        why.append(f"mass={m:.3g} kg, density={rho:.0f} kg/m^3 -> size={sz:.3f} m")
        why.append(f"hardness={hd:.2f} -> cleavage={cl}")
    elif kind == "body":
        m = float(record.get("mass_kg", 0.0))
        sf = float(record.get("structural_fraction", 0.0))
        h = float(record.get("height_m", 0.0))
        w = float(record.get("width_m", 0.0))
        ns = int(record.get("n_supports", 2))
        why.append(f"mass={m:.2f} kg, structural_fraction={sf:.2f}")
        why.append(f"height={h:.2f} m, width={w:.2f} m -> {ns} supports")
    else:
        why.append(f"kind={kind}")

    return {
        "label_en": label_en,
        "label_ru": label_ru,
        "why": why,
    }
