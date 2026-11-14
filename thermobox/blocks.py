"""Physical block-based action VM, evolution, imitation, and chemistry-consistent building.

Implements W8:
- Physical primitive blocks, each with an energy cost grounded in physics:
  - SENSE(prop, direction): sensory transduction cost
  - MOVE(dir): mechanical work = force * distance (scaled by MatterLayer/matter_effects)
  - TAKE(cid_or_target, mass): mechanical pickup work; transfers mass & thermal energy
  - RELEASE(cid, mass): deposits mass & thermal energy into cell MatterLayer
  - APPLY_HEAT(energy_per_mass): transfers energy from agent store to matter thermal energy (dE = m * c_p * dT)
  - COMBINE(cid_a, cid_b): chemical reaction via Chem.react, only if thermodynamics permits
  - EMIT(signal, price): broadcasts signal/motif to cellmates at energy cost
  - REMEMBER(slot, reg) / RECALL(slot, reg): working-memory read/write with storage cost
  - IF(cond_reg, cmp_mode, target_pc): conditional branch over sensations/body state
  - CALL(sub_id): subroutine call with storage overhead
  - EVAL(): portfolio energy calculation (choose_body) as a costly block (cost > 0)
  - CONSUME(cid_slot, mass): metabolic intake from inventory
  - OFFER(target_slot): barter proposal with cellmate
  - HALT(): end turn

- Costs (W9): every price is a law, not a fitted fraction. EVAL costs the
  nervous tissue's share of basal metabolism for one tick (Raichle & Gusnard
  2002, PNAS 99:10237) with brain mass from mammalian allometry (Jerison 1973;
  Martin 1981); MOVE is net walking work (Das Gupta et al. 2021); TAKE/RELEASE
  is m*g*h; memory, imitation and subroutines cost Landauer bits (Landauer
  1961); the boundary resistance is free convection + radiation; deposits cool
  by lumped capacitance. The remaining fractions are listed in W9_report.md.

- Chemistry-consistent building:
  - Deposited matter in a cell is tracked as (cid, qty, temperature, cohesion).
  - Thermal insulation / body heat loss is derived from Fourier's Law of Heat Conduction
    (J. B. J. Fourier, Theorie analytique de la chaleur, 1822):
      Q_dot = (T_body - T_env) / (R_0 + sum_k L_k / (k_th_k * A))
  - Shelter defense multiplier delegates to thermobox.matter_effects.effect(..., "defend").
  - Fire / combustion is ordinary exothermic oxidation in chem, continuing when
    reactants/oxidizer are present and T allows Arrhenius/barrier activation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from thermobox.contracts import (
    A_CONSUME,
    A_HARVEST,
    A_IDLE,
    A_MOVE,
    A_OFFER,
    G_CARRY,
    G_METAB,
    G_SPEED,
    INV_SLOTS,
    PROP_DIM,
    P_DENSITY,
    P_ENERGY_YIELD,
    P_HARDNESS,
    P_NUTRITION,
    P_POWER,
    P_STABILITY,
    P_TOXICITY,
)
from thermobox import genetics
from thermobox import inventory as inv
from thermobox import matter_effects
from thermobox.climate import _compound_gas_name, _gas_name_to_cid, fire_route
from thermobox.fire import cp_from_atoms, eyring_rate, parcel_ignition
from thermobox.physics.thermo import K_B
from thermobox.planet_gen import T_REF_K


# ---------------- Physical Constants (Reduced Units) ----------------
# Reduced Boltzmann constant K_B = 1.0 imported from thermobox.physics.thermo.
# Dulong-Petit molar/molecular heat capacity scale: 3 * K_B per atom in reduced units.
_DULONG_PETIT_PER_ATOM: float = 3.0 * K_B

# W9: every remaining price below is a *law*, not a fitted fraction. The unit of
# every energy quantity here is the simulation's own energy unit (one RT*parcel in
# SI worlds), and `base_metab` is one tick of basal metabolism in that unit, so a
# price written as `x * base_metab` is "x ticks of basal burn".

# -- Mechanical work (W = F * d, joules) -------------------------------------
GRAVITY_M_S2: float = 9.80665          # CGPM 1901 standard gravity (exact by definition)
WALKING_NET_J_PER_KG_M: float = 2.4    # Das Gupta et al. 2021, Eur J Appl Physiol, net walking cost
MANUAL_HANDLING_J_PER_KG: float = 9.80665   # lifting 1 kg by 1 m: m*g*h, the same standard gravity
_SOURCE_WALKING = "Das Gupta et al. 2021, doi:10.1007/s00421-021-04740-2 (net walking ~2.4 J/kg/m)"
_SOURCE_GRAVITY = "CGPM 1901 standard gravity g = 9.80665 m/s^2"
_SOURCE_ICRP = "ICRP 1975 Publication 23, Report of the Task Group on Reference Man"
_SOURCE_RAICHLE = "Raichle & Gusnard 2002, PNAS 99:10237 (brain ~20% of resting metabolism)"
_SOURCE_JERISON = "Jerison 1973, Evolution of the Brain and Intelligence; Martin 1981, Nature 293:57"
_SOURCE_ATP = "Berg, Tymoczko & Stryer, Biochemistry (ATP hydrolysis ~-50 kJ/mol, ~7.3 kcal/mol)"
_SOURCE_MARTIN_1981 = "Martin 1981, Nature 293:57 (brain-body exponent 0.75)"

# -- Organism (from thermobox/data/world_scale.json, the world's declared body) --
_SCALE = json.loads((Path(__file__).resolve().parent / "data" / "world_scale.json").read_text(encoding="utf-8"))
_ORG = _SCALE["organism"]
BODY_MASS_KG: float = float(_ORG["reference_mass_kg"])
BASAL_KJ_DAY: float = float(_ORG["basal_kJ_day"])
TICKS_PER_DAY: int = int(_SCALE.get("ticks_per_day", 24))
_WALKING_J_PER_TICK: float = WALKING_NET_J_PER_KG_M * BODY_MASS_KG * float(_SCALE["cell_edge_m"])
# Basal burn of the reference body in one tick, in joules: the denominator of `base_metab`.
_BASAL_J_PER_TICK: float = BASAL_KJ_DAY * 1000.0 / TICKS_PER_DAY

# -- Nervous tissue (the EVAL price) -----------------------------------------
BRAIN_SHARE_OF_BMR: float = 0.20       # Raichle & Gusnard 2002
BRAIN_ALLOMETRY_K: float = 0.12        # Jerison 1973 form, k from the ICRP reference brain (1.4 kg at 70 kg)
BRAIN_ALLOMETRY_EXPONENT: float = 0.75 # Martin 1981
# Brain mass of the reference body, kg -- allometric, not tabulated.
BRAIN_MASS_KG: float = BRAIN_ALLOMETRY_K * BODY_MASS_KG ** BRAIN_ALLOMETRY_EXPONENT
# Energy a nervous system spends per decision (one tick), fraction of one tick of BMR.
DECISION_COST_FRAC: float = BRAIN_SHARE_OF_BMR / TICKS_PER_DAY
# Information cost of one bit: Landauer at 310 K, k_B T ln2 (Landauer 1961, IBM J. Res. Dev. 5:183).
K_B_J_PER_K: float = 1.380649e-23
BODY_TEMPERATURE_K: float = 310.15
LANDAUER_J_PER_BIT: float = K_B_J_PER_K * BODY_TEMPERATURE_K * math.log(2.0)
_SOURCE_LANDAUER = "Landauer 1961, IBM J. Res. Dev. 5:183 (k_B T ln 2)"
# One ATP hydrolysis event, joules (Berg, Tymoczko & Stryer).
ATP_J: float = 50.0e3 / 6.02214076e23

# -- Thermal boundary (Fourier + Stefan-Boltzmann) ---------------------------
STEFAN_BOLTZMANN_W_M2_K4: float = 5.670374419e-8     # exact SI value (CODATA)
BODY_EMISSIVITY: float = 0.98          # human skin IR emissivity (Steketee 1973, Phys Med Biol 18:686)
# Air properties at 300 K, 1 atm (Incropera & DeWitt, Fundamentals of Heat and Mass Transfer):
AIR_K_W_M_K: float = 0.0263            # thermal conductivity
AIR_NU_M2_S: float = 15.89e-6          # kinematic viscosity
AIR_ALPHA_M2_S: float = 22.5e-6        # thermal diffusivity
AIR_BETA_PER_K: float = 1.0 / 300.0    # volumetric expansion (ideal gas, 1/T)
# Reference body geometry (ICRP 1975 Publ. 23 reference man): sphere of A = 1.8 m^2.
SURFACE_AREA_M2: float = 1.8
BODY_RADIUS_M: float = math.sqrt(SURFACE_AREA_M2 / (4.0 * math.pi))
# Free-convection coefficient h = Nu * k / L, Nu from the standard laminar correlation
# Nu = 0.59 Ra^(1/4) (Incropera & DeWitt, Table 9.1). Computed once for the reference
# body at 300 K; it is a property of the body and the air, not a tuning coefficient.
_RA = (GRAVITY_M_S2 * AIR_BETA_PER_K * 20.0 * BODY_RADIUS_M ** 3) / (AIR_NU_M2_S * AIR_ALPHA_M2_S)
H_CONV_W_M2_K: float = 0.59 * _RA ** 0.25 * AIR_K_W_M_K / BODY_RADIUS_M
# Radiative (linearised) coefficient 4*eps*sigma*T^3 at 300 K.
H_RAD_W_M2_K: float = 4.0 * BODY_EMISSIVITY * STEFAN_BOLTZMANN_W_M2_K4 * 300.0 ** 3
# Series resistance of the bare boundary, K/W: 1 / ((h_conv + h_rad) * A).
R_BARE_K_W: float = 1.0 / ((H_CONV_W_M2_K + H_RAD_W_M2_K) * SURFACE_AREA_M2)

# -- Cell air column (heat capacity of the patch the deposit heats) ----------
CELL_EDGE_M: float = float(_SCALE["cell_edge_m"])
AIR_DENSITY_KG_M3: float = 1.177        # 300 K, 1 atm (Incropera & DeWitt)
AIR_CP_J_KG_K: float = 1005.0           # dry air, 300 K (Incropera & DeWitt)
MOLAR_MASS_AIR_KG_MOL: float = 0.0289647  # dry air (US Standard Atmosphere 1976)
# Ideal-gas scale height H = R T / (M g): the depth of the atmosphere the patch sees.
AIR_COLUMN_HEIGHT_M: float = 8.314462618 * 300.0 / (MOLAR_MASS_AIR_KG_MOL * GRAVITY_M_S2)

# -- Deposited matter --------------------------------------------------------
# Thermal conductivity of a deposited compound. The engine's own property vector
# already carries a dimensionless density (P_DENSITY, a fraction of the densest
# element) and a hardness (P_HARDNESS); a dense, hard body conducts heat better
# than a loose one. k = k_solid * density * (0.5 + 0.5 * hardness), with the solid
# scale of the densest element the world contains (real C ~ 0.1 W/m/K, Fe ~ 80).
_K_SOLID_W_M_K: float = 0.1
# Density of the densest chemical element (iron, 7874 kg/m^3 at 293 K, CRC Handbook):
# P_DENSITY is expressed as a fraction of it, so this is the scale, not a fit.
DENSEST_ELEMENT_KG_M3: float = 7874.0
# Passive relaxation of deposited matter toward the cell's air temperature is a
# lumped-capacitance (Newton) cooling step: dT/dt = -(T - T_air)/tau with
# tau = m*c_p*R_conv. The fraction of the remaining difference closed per tick is
# 1 - exp(-dt/tau), computed per call from the deposit's mass, its Dulong-Petit heat
# capacity and the bare boundary resistance above, so no rate constant is stored.
_TICK_SECONDS: float = 86400.0 / TICKS_PER_DAY

# -- Cost bookkeeping --------------------------------------------------------
# Fractions of one tick of basal metabolism for operations that are *not* mechanical
# work and have no measured joule value in the engine. Each is listed in W9_report.md
# with its justification; none is used for EVAL (which is derived above).
_SENSE_COST_FRAC: float = 0.02
_MEM_COST_FRAC: float = 0.015
_LOGIC_COST_FRAC: float = 0.01
_CALL_COST_FRAC: float = 0.02
_INSTR_BITS: int = 8 + 4 * 16          # opcode + four int16 arguments
_IMITATE_COST_FRAC: float = 0.10
_EMIT_MIN_COST_FRAC: float = 0.05
# COMBINE handling work: the activation energy is paid by chem.react; the handling
# itself is one ATP-scale event per reaction (below the float32 resolution of a
# typical energy store, so it is expressed as a small fraction of a basal tick).
_COMBINE_FRAC: float = 0.05

# ---------------- Block Opcode Table ----------------
MAX_BLOCK_PROGRAM_LEN: int = 32
MAX_SUBROUTINES: int = 8
MAX_SUB_LEN: int = 8
NUM_REGS: int = 8
NUM_MEM_SLOTS: int = 4
DEFAULT_STEP_BUDGET: int = 16

B_OPS: dict[str, int] = {
    "NOP": 0,
    "SENSE": 1,
    "MOVE": 2,
    "TAKE": 3,
    "RELEASE": 4,
    "APPLY_HEAT": 5,
    "COMBINE": 6,
    "EMIT": 7,
    "REMEMBER": 8,
    "RECALL": 9,
    "IF": 10,
    "CALL": 11,
    "EVAL": 12,
    "CONSUME": 13,
    "OFFER": 14,
    "HALT": 15,
}
B_OP_NAMES: dict[int, str] = {v: k for k, v in B_OPS.items()}
N_B_OPS: int = len(B_OPS)

# SENSE property selectors
SENSE_ENERGY: int = 0
SENSE_HEALTH: int = 1
SENSE_TEMP: int = 2
SENSE_CARRIED_MASS: int = 3
SENSE_CELL_BIO: int = 4
SENSE_CELL_WASTE: int = 5
SENSE_CELL_MATTER_MASS: int = 6
SENSE_CELL_MATTER_TEMP: int = 7
SENSE_NEIGH_AGENTS: int = 8
SENSE_SIGNAL: int = 9
N_SENSE_PROPS: int = 10

# Directions: 0=here, 1=(1,0), 2=(-1,0), 3=(0,1), 4=(0,-1)
DIRS: tuple[tuple[int, int], ...] = ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))


def compound_heat_capacity(chem: Any, cid: int) -> float:
    """Molecular heat capacity C_p in reduced units via Dulong-Petit (3 * K_B * n_atoms)."""
    atoms, _ = chem.graph(int(cid))
    return float(max(1, len(atoms)) * _DULONG_PETIT_PER_ATOM)


def joules_per_energy_unit(base_metab: float) -> float:
    """Joules per simulation energy unit, read from the world's own body.

    ``base_metab`` is one tick of basal metabolism in simulation units and the
    reference body burns ``BASAL_KJ_DAY / TICKS_PER_DAY`` per tick, so
    ``base_metab`` units * (basal joules per tick / base_metab) = joules. For the
    default config (``base_metab = 1``) this is one tick of basal burn.
    """
    return _BASAL_J_PER_TICK / float(max(1e-12, base_metab))


def walk_work(base_metab: float = 1.0, move_mult: float = 1.0) -> float:
    """Energy of crossing one cell edge: net walking cost * body mass * cell edge.

    W = c_walk * m * d (Das Gupta et al. 2021: 2.4 J/kg/m net walking cost), with
    the terrain multiplier the engine already charges. This is the same physical
    quantity ``sim.step`` charges for a MOVE (``body_walk_work``), reproduced here
    so the block VM can price a move without touching the resolver.
    """
    return (_WALKING_J_PER_TICK / joules_per_energy_unit(base_metab)) * float(max(0.0, move_mult))


def handling_work(mass_kg: float, base_metab: float = 1.0) -> float:
    """Work of taking or placing ``mass_kg``: lifting it one metre, m*g*h."""
    return MANUAL_HANDLING_J_PER_KG * float(max(0.0, mass_kg)) / joules_per_energy_unit(base_metab)


def block_energy_cost(
    op: int,
    a: int = 0,
    b: int = 0,
    c: int = 0,
    *,
    base_metab: float = 1.0,
    mass: float = 1.0,
    move_mult: float = 1.0,
) -> float:
    """Physical energy cost of executing a single block instruction.

    Units: simulation energy units (see ``joules_per_energy_unit``). Every price
    is either measured mechanical work, a thermodynamic quantity, or a listed
    fraction of one basal tick (the last group is enumerated in W9_report.md):

    - SENSE: ``_SENSE_COST_FRAC`` * base_metab (sensory transduction; no joule
      figure is measured in the engine, so it is the smallest listed fraction)
    - MOVE: ``walk_work`` (net walking cost * body mass * cell edge)
    - TAKE / RELEASE: ``handling_work`` (m*g*h for the handled mass)
    - APPLY_HEAT: the energy the instruction transfers (paid exactly, see run_batch)
    - COMBINE: ``_COMBINE_FRAC`` * base_metab (reaction activation is paid by chem.react)
    - EMIT: ``_EMIT_MIN_COST_FRAC`` * base_metab per signal (broadcast floor)
    - REMEMBER / RECALL: ``_MEM_COST_FRAC`` * base_metab
    - IF: ``_LOGIC_COST_FRAC`` * base_metab
    - CALL: ``_CALL_COST_FRAC`` * base_metab
    - EVAL: ``DECISION_COST_FRAC`` * base_metab -- nervous tissue's share of basal
      metabolism for one tick (Raichle & Gusnard 2002), not a fitted number
    - CONSUME / OFFER: ``_LOGIC_COST_FRAC`` * base_metab
    - NOP / HALT: 0.0
    """
    bm = float(max(1e-6, base_metab))
    if op == B_OPS["NOP"] or op == B_OPS["HALT"]:
        return 0.0
    if op == B_OPS["SENSE"]:
        return _SENSE_COST_FRAC * bm
    if op == B_OPS["MOVE"]:
        return walk_work(bm, move_mult)
    if op == B_OPS["TAKE"] or op == B_OPS["RELEASE"]:
        return handling_work(mass, bm)
    if op == B_OPS["APPLY_HEAT"]:
        # The transfer itself is the price; run_batch pays exactly what it moves.
        return float(max(0.0, mass))
    if op == B_OPS["COMBINE"]:
        return _COMBINE_FRAC * bm
    if op == B_OPS["EMIT"]:
        return _EMIT_MIN_COST_FRAC * bm
    if op == B_OPS["REMEMBER"] or op == B_OPS["RECALL"]:
        return _MEM_COST_FRAC * bm
    if op == B_OPS["IF"]:
        return _LOGIC_COST_FRAC * bm
    if op == B_OPS["CALL"]:
        return _CALL_COST_FRAC * bm
    if op == B_OPS["EVAL"]:
        return DECISION_COST_FRAC * bm
    if op == B_OPS["CONSUME"] or op == B_OPS["OFFER"]:
        return _LOGIC_COST_FRAC * bm
    return 0.0


# ---------------- Chemistry-Consistent Building & Fourier Law ----------------

def deposit_conductivity_k(prop_row: np.ndarray) -> float:
    """Thermal conductivity (W/m/K) of a deposited compound from its own property vector.

    The engine already derives a dimensionless density (P_DENSITY: a fraction of the
    densest element) and a hardness (P_HARDNESS: bond order per valence). A dense,
    hard body conducts heat better than a loose one, so
    ``k = _K_SOLID_W_M_K * density * (0.5 + 0.5 * hardness)``: a dense solid sits at
    the solid scale, a loose deposit at half of it. No per-substance table.
    """
    rho = float(np.clip(prop_row[P_DENSITY], 0.0, 1.0))
    hard = float(np.clip(prop_row[P_HARDNESS], 0.0, 1.0))
    return float(_K_SOLID_W_M_K * rho * (0.5 + 0.5 * hard))


def fourier_heat_loss(
    body_temp: float,
    env_temp: float,
    surface_area: float,
    deposit_props: np.ndarray | None,
    deposit_qtys: np.ndarray | None,
    deposit_masses: np.ndarray | None = None,
    deposit_cohesion: np.ndarray | None = None,
    *,
    body_temp_K: float | None = None,
    env_temp_K: float | None = None,
) -> float:
    """Heat flux Q_dot (W) from a body to its environment through deposited matter.

    Source: J. B. J. Fourier, *Theorie analytique de la chaleur* (1822):
        Q_dot = (T_body - T_env) / R_eff,   R_eff = R_bare + sum_k L_k / (k_th_k * A)

    - R_bare = R_BARE_K_W: the bare boundary resistance of the reference body,
      1 / ((h_conv + h_rad) * A), with h_conv from the laminar free-convection
      correlation Nu = 0.59 Ra^(1/4) and h_rad = 4 eps sigma T^3 (see the constants).
    - L_k = m_k / (rho_kg_m3 * A): each deposit is spread over the body's surface
      area, so its thickness follows from its mass and bulk density.
    - k_th_k = deposit_conductivity_k(properties of the compound).

    Temperatures are simulation units. When the caller knows the absolute scale
    (``body_temp_K`` / ``env_temp_K``) the flux is evaluated in kelvin; otherwise
    the reduced difference is used, which is the same flux up to that scale.
    Positive Q_dot means heat leaves the body (cooling when T_body > T_env).
    """
    A = max(float(surface_area), 1e-4)
    if body_temp_K is not None and env_temp_K is not None:
        dT = float(body_temp_K) - float(env_temp_K)
    else:
        dT = float(body_temp) - float(env_temp)
    r_eff = float(R_BARE_K_W)
    if deposit_props is not None and deposit_qtys is not None:
        props = np.asarray(deposit_props, dtype=np.float64)
        qtys = np.asarray(deposit_qtys, dtype=np.float64)
        if props.ndim == 1 and props.size == PROP_DIM:
            props = props.reshape(1, PROP_DIM)
        if qtys.ndim == 0:
            qtys = qtys.reshape(1)
        k_n = min(props.shape[0], qtys.shape[0])
        for k in range(k_n):
            q = float(qtys[k])
            if q <= 0.0:
                continue
            m_k = float(deposit_masses[k]) if deposit_masses is not None else q
            # Bulk density of the deposit: the densest element's density scaled by
            # the compound's own dimensionless density property.
            rho_kg_m3 = max(float(props[k, P_DENSITY]), 1e-3) * DENSEST_ELEMENT_KG_M3
            thickness = m_k / (rho_kg_m3 * A)
            k_th = max(deposit_conductivity_k(props[k]), 1e-4)
            r_eff += thickness / (k_th * A)
    return float(dT / r_eff)


def shelter_defense_multiplier(
    deposit_props: np.ndarray | None,
    deposit_qtys: np.ndarray | None,
) -> float:
    """Protection/defense multiplier from deposited cell matter via matter_effects."""
    if deposit_props is None or deposit_qtys is None:
        return 1.0
    p_arr = np.asarray(deposit_props, dtype=np.float32)
    q_arr = np.asarray(deposit_qtys, dtype=np.float32)
    if p_arr.size == 0 or q_arr.size == 0 or float(np.sum(np.maximum(q_arr, 0.0))) <= 0.0:
        return 1.0
    return float(matter_effects.effect(p_arr, q_arr, "defend")["multiplier"])


class MatterDepositState:
    """Tracks (cid, qty, temperature, cohesion) per cell deposit & carried thermal state.

    Bridges to MatterLayer when present so cm_cid and cm_qty stay synchronized.
    """

    def __init__(self, n_cells: int, n_agents: int, matter_layer: Any = None, ambient_temp: float = 0.0):
        # ambient_temp is the cell's air temperature in simulation units. A world
        # that knows its absolute temperature (planet_gen) passes it in; otherwise
        # 0.0 is the engine's own reference (a deposit is then at air temperature,
        # i.e. no invented gradient).
        self.C = int(n_cells)
        self.N = int(n_agents)
        self.matter_layer = matter_layer
        self.ambient_temp = float(ambient_temp)
        if matter_layer is not None:
            self.cm_cid = matter_layer.cm_cid
            self.cm_qty = matter_layer.cm_qty
        else:
            self.cm_cid = np.full((self.C, 4), -1, dtype=np.int32)
            self.cm_qty = np.zeros((self.C, 4), dtype=np.float32)
        self.cm_temp = np.full((self.C, 4), self.ambient_temp, dtype=np.float32)
        self.cm_cohesion = np.zeros((self.C, 4), dtype=np.float32)
        self.cell_temp = np.full(self.C, self.ambient_temp, dtype=np.float32)
        self.inv_temp = np.full((self.N, INV_SLOTS), self.ambient_temp, dtype=np.float32)
        self.cell_signal = np.zeros(self.C, dtype=np.int64)
        self.cell_signal_motif: dict[int, np.ndarray] = {}
        self.cell_signal_sender: dict[int, int] = {}
        self.cell_signal_tick = np.full(self.C, -1, dtype=np.int64)
        self.signal_ttl_ticks = 1   # a broadcast is heard in the tick it was made

    def age_signals(self, tick: int) -> None:
        """Forget broadcasts older than ``signal_ttl_ticks`` (no free memory in a cell)."""
        stale = (self.cell_signal_tick >= 0) & (tick - self.cell_signal_tick > self.signal_ttl_ticks)
        if np.any(stale):
            self.cell_signal[stale] = 0
            self.cell_signal_tick[stale] = -1
            for c in np.flatnonzero(stale).tolist():
                self.cell_signal_motif.pop(c, None)
                self.cell_signal_sender.pop(c, None)

    def ensure_agent_capacity(self, n_agents: int) -> None:
        if n_agents > self.inv_temp.shape[0]:
            extra = n_agents - self.inv_temp.shape[0]
            pad = np.full((extra, INV_SLOTS), self.ambient_temp, dtype=np.float32)
            self.inv_temp = np.vstack([self.inv_temp, pad])
            self.N = n_agents

    def deposit(self, cell: int, cid: int, qty: float, temp: float, chem: Any) -> float:
        """Deposit qty of cid at temperature `temp` into cell; conserves mass & thermal energy."""
        if qty <= 0.0:
            return 0.0
        cell = int(cell)
        cid = int(cid)
        qty = float(qty)
        temp = float(temp)
        props = chem.properties(cid)
        coh_new = float(np.clip(0.5 * (props[P_HARDNESS] + props[P_STABILITY]), 0.0, 1.0))

        for s in range(4):
            if self.cm_cid[cell, s] == cid:
                old_q = float(self.cm_qty[cell, s])
                old_t = float(self.cm_temp[cell, s])
                new_q = old_q + qty
                if new_q > 0.0:
                    self.cm_temp[cell, s] = np.float32((old_q * old_t + qty * temp) / new_q)
                    self.cm_cohesion[cell, s] = np.float32(
                        (old_q * float(self.cm_cohesion[cell, s]) + qty * coh_new) / new_q
                    )
                self.cm_qty[cell, s] = np.float32(new_q)
                return qty

        for s in range(4):
            if self.cm_cid[cell, s] < 0 or self.cm_qty[cell, s] <= 0.0:
                self.cm_cid[cell, s] = cid
                self.cm_qty[cell, s] = np.float32(qty)
                self.cm_temp[cell, s] = np.float32(temp)
                self.cm_cohesion[cell, s] = np.float32(coh_new)
                return qty

        return 0.0

    def pickup(self, cell: int, cid: int, qty: float) -> tuple[float, float]:
        """Remove up to qty of cid from cell; returns (taken_qty, temp_of_taken)."""
        if qty <= 0.0:
            return 0.0, float(self.cell_temp[int(cell)])
        cell = int(cell)
        cid = int(cid)
        qty = float(qty)
        for s in range(4):
            if self.cm_cid[cell, s] == cid and self.cm_qty[cell, s] > 0.0:
                current = float(self.cm_qty[cell, s])
                temp = float(self.cm_temp[cell, s])
                taken = min(qty, current)
                rem = current - taken
                if rem <= 1e-9:
                    self.cm_qty[cell, s] = 0.0
                    self.cm_cid[cell, s] = -1
                    self.cm_temp[cell, s] = np.float32(self.cell_temp[cell])
                    self.cm_cohesion[cell, s] = 0.0
                else:
                    self.cm_qty[cell, s] = np.float32(rem)
                return taken, temp
        return 0.0, float(self.cell_temp[cell])

    def cell_total_mass(self, cell: int, chem: Any) -> float:
        cell = int(cell)
        tot = 0.0
        for s in range(4):
            c = int(self.cm_cid[cell, s])
            q = float(self.cm_qty[cell, s])
            if c >= 0 and q > 0.0:
                tot += float(chem.mass(c)) * q
        return tot

    def cell_heat_capacity_J_K(self) -> float:
        """Heat capacity of the air column over one cell (J/K).

        The cell is a 1 km square patch of atmosphere; its heat capacity is the
        column's mass times its specific heat. Air density 1.177 kg/m^3 and
        c_p = 1005 J/kg/K at 300 K, 1 atm (Incropera & DeWitt); the column height
        is the ideal-gas scale height RT/(M g) with the world's own gravity.
        """
        return CELL_EDGE_M * CELL_EDGE_M * AIR_COLUMN_HEIGHT_M * AIR_DENSITY_KG_M3 * AIR_CP_J_KG_K

    def cell_mean_temp(self, cell: int) -> float:
        cell = int(cell)
        mask = (self.cm_cid[cell] >= 0) & (self.cm_qty[cell] > 0.0)
        if not np.any(mask):
            return float(self.cell_temp[cell])
        qs = self.cm_qty[cell][mask]
        ts = self.cm_temp[cell][mask]
        return float(np.sum(qs * ts) / max(float(np.sum(qs)), 1e-9))

    def total_deposited_mass(self, chem: Any) -> float:
        mask = (self.cm_cid >= 0) & (self.cm_qty > 0.0)
        if not np.any(mask):
            return 0.0
        cids = self.cm_cid[mask]
        qtys = self.cm_qty[mask]
        uniq = np.unique(cids)
        masses = {int(c): float(chem.mass(int(c))) for c in uniq}
        return float(sum(masses[int(c)] * float(q) for c, q in zip(cids, qtys)))

    def cell_heat_loss(self, cell: int, body_temp: float, surface_area: float, chem: Any,
                       *, body_temp_K: float | None = None, env_temp_K: float | None = None) -> float:
        """Heat loss (W) of an agent at `cell` via Fourier's Law over deposited matter."""
        cell = int(cell)
        mask = (self.cm_cid[cell] >= 0) & (self.cm_qty[cell] > 0.0)
        if not np.any(mask):
            return fourier_heat_loss(body_temp, float(self.cell_temp[cell]), surface_area, None, None,
                                     body_temp_K=body_temp_K, env_temp_K=env_temp_K)
        cids = self.cm_cid[cell][mask]
        qtys = self.cm_qty[cell][mask]
        props = np.array([chem.properties(int(c)) for c in cids], dtype=np.float32)
        masses = np.array([chem.mass(int(c)) * float(q) for c, q in zip(cids, qtys)], dtype=np.float64)
        cohs = self.cm_cohesion[cell][mask]
        return fourier_heat_loss(
            body_temp,
            float(self.cell_temp[cell]),
            surface_area,
            props,
            qtys,
            deposit_masses=masses,
            deposit_cohesion=cohs,
            body_temp_K=body_temp_K,
            env_temp_K=env_temp_K,
        )

    def step_combustion_and_cooling(self, chem: Any, rng: np.random.Generator, sim: Any = None) -> int:
        """Advance exothermic oxidation (fire/combustion) via Eyring kinetics, plus passive cooling.

        Reuses ``thermobox.fire`` (Eyring rate ``k_B*T/h * exp(-Ea/(R*T))``, Dulong-Petit
        ``cp_from_atoms``) and ``thermobox.climate.fire_route`` with the cell's atmospheric
        oxidizer (``chem.ox_cid`` / ``climate_state.gas_mol``). Combustion heat warms the
        products; products and unburned fuel remain in the cell.
        Returns count of combustion events fired.
        """
        fired = 0
        sim_ref = sim if sim is not None else getattr(self, "_sim", None)
        climate_state = getattr(sim_ref, "climate_state", None) if sim_ref is not None else None
        ox_cid = getattr(chem, "ox_cid", None)
        if ox_cid is None and climate_state is not None:
            ox_cid = _gas_name_to_cid(chem, "O2")
        ox_i = None
        if climate_state is not None and "O2" in getattr(climate_state, "species", ()):
            ox_i = climate_state.index("O2")

        pm = float(getattr(getattr(sim_ref, "eco", None), "parcel_moles", 0.0) or 0.0)
        if pm <= 0.0:
            pm = 1.0
        tpd = max(1, int(getattr(getattr(sim_ref, "cfg", None), "ticks_per_day", TICKS_PER_DAY)))
        dt_s = 86400.0 / float(tpd)
        t_ref_k = float(T_REF_K)

        active_cells = np.flatnonzero(np.any((self.cm_cid >= 0) & (self.cm_qty > 0.0), axis=1))
        for cell in active_cells:
            cell = int(cell)
            t_air_k = float(climate_state.T_air_K[cell]) if climate_state is not None else t_ref_k
            if ox_cid is not None and int(ox_cid) >= 0:
                for s in range(4):
                    cid_s = int(self.cm_cid[cell, s])
                    qty_s = float(self.cm_qty[cell, s])
                    if cid_s < 0 or qty_s <= 0.0 or cid_s == int(ox_cid):
                        continue
                    t_slot_sim = float(self.cm_temp[cell, s])
                    dT_sim = t_slot_sim - float(self.cell_temp[cell])
                    t_slot_k = max(1.0, t_air_k + dT_sim * t_ref_k)
                    if t_slot_sim <= float(self.cell_temp[cell]) and t_slot_k <= t_air_k:
                        continue
                    route = fire_route(chem, cid_s, int(ox_cid))
                    if route is None:
                        continue
                    ea = float(route["Ea_J_mol"])
                    dh = float(route["dH_J_mol"])
                    stoich = route["stoich"]
                    ox_need = float(stoich["ox"])
                    if climate_state is not None and ox_i is not None:
                        ox_avail_mol = float(climate_state.gas_mol[cell, ox_i])
                    else:
                        ox_avail_mol = sum(
                            float(self.cm_qty[cell, j]) * pm
                            for j in range(4)
                            if int(self.cm_cid[cell, j]) == int(ox_cid) and float(self.cm_qty[cell, j]) > 0.0
                        )
                    if ox_need > 0.0 and ox_avail_mol <= 0.0:
                        continue
                    fuel_mol = qty_s * pm
                    k_rate = eyring_rate(t_slot_k, ea)
                    burn_mol = min(fuel_mol, fuel_mol * k_rate * dt_s)
                    if ox_need > 0.0:
                        burn_mol = min(burn_mol, ox_avail_mol / ox_need)
                    # Same kinetics floor as climate.ignite_and_burn: >= 1 mol per tick.
                    if burn_mol < 1.0:
                        continue
                    burn_parcels = min(qty_s, burn_mol / pm)
                    if burn_parcels <= 0.0:
                        continue
                    ox_consumed_mol = ox_need * burn_mol
                    ox_consumed_parcels = ox_consumed_mol / pm

                    # Consume fuel from this specific slot (not pickup(), which picks first matching slot)
                    rem = qty_s - burn_parcels
                    if rem <= 1e-9:
                        self.cm_qty[cell, s] = 0.0
                        self.cm_cid[cell, s] = -1
                        self.cm_temp[cell, s] = np.float32(self.cell_temp[cell])
                        self.cm_cohesion[cell, s] = 0.0
                    else:
                        self.cm_qty[cell, s] = np.float32(rem)

                    # Consume atmospheric oxidant (and keep body_boundary consistent with MatterLayer)
                    if climate_state is not None and ox_i is not None:
                        climate_state.gas_mol[cell, ox_i] = max(0.0, float(climate_state.gas_mol[cell, ox_i]) - ox_consumed_mol)
                        if self.matter_layer is not None and sim_ref is not None and hasattr(sim_ref, "body_boundary"):
                            ox_atoms = np.bincount(chem.graph(int(ox_cid))[0], minlength=sim_ref.cfg.n_elements).astype(np.float64)
                            sim_ref.body_boundary[:sim_ref.cfg.n_elements] -= ox_atoms * ox_consumed_parcels
                    elif ox_consumed_parcels > 0.0:
                        self.pickup(cell, int(ox_cid), ox_consumed_parcels)

                    heat_j = max(0.0, -dh * burn_mol)
                    prod_cp_j_k = 0.0
                    for pc_id, coef in stoich["products"].items():
                        p_atoms, _ = chem.graph(int(pc_id))
                        prod_cp_j_k += cp_from_atoms(len(p_atoms)) * (float(coef) * burn_mol)
                    new_t_k = t_slot_k + heat_j / max(prod_cp_j_k, 1e-6)
                    new_t_sim = float(self.cell_temp[cell]) + (new_t_k - t_air_k) / t_ref_k
                    for pc_id, coef in stoich["products"].items():
                        pq_parcels = float(coef) * burn_parcels
                        dep = self.deposit(cell, int(pc_id), pq_parcels, new_t_sim, chem)
                        rem_p = pq_parcels - dep
                        if rem_p > 1e-12 and climate_state is not None:
                            gname = _compound_gas_name(chem, int(pc_id))
                            if gname is not None and gname in getattr(climate_state, "species", ()):
                                climate_state.gas_mol[cell, climate_state.index(gname)] += rem_p * pm
                                if self.matter_layer is not None and sim_ref is not None and hasattr(sim_ref, "body_boundary"):
                                    p_atoms = np.bincount(chem.graph(int(pc_id))[0], minlength=sim_ref.cfg.n_elements).astype(np.float64)
                                    sim_ref.body_boundary[:sim_ref.cfg.n_elements] += p_atoms * rem_p
                    fired += 1

            # Passive lumped-capacitance cooling toward the cell's air temperature:
            # dT/dt = -(T - T_air) / (m*c_p*R_conv); the fraction closed in one tick is
            # 1 - exp(-dt/tau), computed from the deposit's own mass and heat capacity.
            for s in range(4):
                cid_s = int(self.cm_cid[cell, s])
                qty_s = float(self.cm_qty[cell, s])
                if cid_s >= 0 and qty_s > 0.0:
                    m_s = qty_s * float(chem.mass(cid_s))
                    cp_s = qty_s * compound_heat_capacity(chem, cid_s)
                    tau = max(m_s * cp_s * R_BARE_K_W, 1e-9)
                    frac = float(-math.expm1(-_TICK_SECONDS / tau)) if tau > 0 else 1.0
                    frac = min(1.0, max(0.0, frac))
                    dt = float(self.cell_temp[cell]) - float(self.cm_temp[cell, s])
                    self.cm_temp[cell, s] = np.float32(float(self.cm_temp[cell, s]) + frac * dt)
        return fired


# ---------------- Program Representation & Founder Programs ----------------

def make_block_program(instructions: list[tuple[int, int, int, int]], length: int = MAX_BLOCK_PROGRAM_LEN) -> np.ndarray:
    """Pack instruction tuples (op, a, b, c) into np.int16[length, 4] padded with NOP."""
    if length > MAX_BLOCK_PROGRAM_LEN:
        raise ValueError(f"Program length {length} exceeds {MAX_BLOCK_PROGRAM_LEN}")
    prog = np.zeros((length, 4), dtype=np.int16)
    n = min(len(instructions), length)
    if n > 0:
        prog[:n] = np.asarray(instructions[:n], dtype=np.int16)
    return prog


def program_hash(prog: np.ndarray) -> str:
    """Deterministic short SHA-256 hex digest of a block program."""
    arr = np.ascontiguousarray(prog, dtype=np.int16)
    return hashlib.sha256(arr.tobytes()).hexdigest()[:16]


def build_founder_programs() -> dict[str, np.ndarray]:
    """Build the 5 founder action programs + EVAL portfolio program in physical blocks.

    Founders correspond to the 5 body-mode behavioral archetypes plus EVAL,
    each with a complete survival loop (eat if carrying, harvest if biomass is
    available, otherwise perform its archetype action):
    - idle (ждать / экономить энергию)
    - consume (есть при наличии запаса, иначе собирать/искать)
    - harvest (собирать биомассу, есть при наличии запаса)
    - move (искать биомассу по градиенту, собирать и есть)
    - offer (предлагать обмен соседям, иначе собирать/есть/искать)
    - eval_body (EVAL portfolio block + HALT)
    """
    O = B_OPS
    return {
        "idle": make_block_program([
            (O["SENSE"], 0, SENSE_CARRIED_MASS, 0),
            (O["IF"], 0, 0, 6),            # if carrying > 0 goto CONSUME
            (O["SENSE"], 0, SENSE_CELL_BIO, 0),
            (O["IF"], 0, 0, 5),            # if cell_bio > 0 goto TAKE
            (O["HALT"], 0, 0, 0),          # else rest (A_IDLE)
            (O["TAKE"], 0, 4, 0),
            (O["CONSUME"], 0, 8, 0),
            (O["HALT"], 0, 0, 0),
        ]),
        "consume": make_block_program([
            (O["SENSE"], 0, SENSE_CARRIED_MASS, 0),
            (O["IF"], 0, 0, 6),            # if carrying > 0 goto CONSUME
            (O["SENSE"], 0, SENSE_CELL_BIO, 0),
            (O["IF"], 0, 0, 5),            # if cell_bio > 0 goto TAKE
            (O["MOVE"], 1, 0, 0),          # else move east
            (O["TAKE"], 0, 4, 0),
            (O["CONSUME"], 0, 8, 0),
            (O["HALT"], 0, 0, 0),
        ]),
        "harvest": make_block_program([
            (O["SENSE"], 0, SENSE_CARRIED_MASS, 0),
            (O["IF"], 0, 0, 6),            # if carrying > 0 goto CONSUME
            (O["SENSE"], 0, SENSE_CELL_BIO, 0),
            (O["IF"], 0, 0, 5),            # if cell_bio > 0 goto TAKE
            (O["MOVE"], 4, 0, 0),          # else move north
            (O["TAKE"], 0, 6, 0),
            (O["CONSUME"], 0, 8, 0),
            (O["HALT"], 0, 0, 0),
        ]),
        "move": make_block_program([
            (O["SENSE"], 0, SENSE_CARRIED_MASS, 0),
            (O["IF"], 0, 0, 8),            # if carrying > 0 goto CONSUME
            (O["SENSE"], 0, SENSE_CELL_BIO, 0),
            (O["IF"], 0, 0, 7),            # if cell_bio > 0 goto TAKE
            (O["SENSE"], 0, SENSE_CELL_BIO, 1),
            (O["IF"], 0, 0, 9),            # if bio east > 0 goto MOVE east
            (O["MOVE"], 3, 0, 0),          # else move south
            (O["TAKE"], 0, 4, 0),
            (O["CONSUME"], 0, 8, 0),
            (O["MOVE"], 1, 0, 0),
            (O["HALT"], 0, 0, 0),
        ]),
        "offer": make_block_program([
            (O["SENSE"], 0, SENSE_CARRIED_MASS, 0),
            (O["IF"], 0, 0, 8),            # if carrying > 0 goto CONSUME
            (O["SENSE"], 0, SENSE_CELL_BIO, 0),
            (O["IF"], 0, 0, 7),            # if cell_bio > 0 goto TAKE
            (O["SENSE"], 0, SENSE_NEIGH_AGENTS, 0),
            (O["IF"], 0, 0, 9),            # if neighbor present goto OFFER
            (O["MOVE"], 2, 0, 0),          # else move west
            (O["TAKE"], 0, 4, 0),
            (O["CONSUME"], 0, 8, 0),
            (O["OFFER"], 0, 0, 0),
            (O["HALT"], 0, 0, 0),
        ]),
        "eval_body": make_block_program([
            (O["EVAL"], 0, 0, 0),
            (O["HALT"], 0, 0, 0),
        ]),
    }


# ---------------- Batch Block Interpreter ----------------

@dataclass
class BlockAgentState:
    """Per-agent state for the batch block VM (registers, memory, subroutines, signals)."""
    programs: np.ndarray                          # int16[N, L, 4]
    regs: np.ndarray                              # float32[N, 8]
    mem: np.ndarray                               # float32[N, 4]
    subroutines: np.ndarray                       # int16[N, MAX_SUBROUTINES, MAX_SUB_LEN, 4]
    sub_lens: np.ndarray                          # int16[N, MAX_SUBROUTINES]
    last_costs: np.ndarray                        # float32[N]
    total_eval_calls: int = 0
    total_release_calls: int = 0
    total_combine_calls: int = 0
    total_heat_calls: int = 0
    total_emit_calls: int = 0
    total_imitate_calls: int = 0

    @classmethod
    def create(cls, n_agents: int, default_program: np.ndarray | None = None) -> "BlockAgentState":
        progs = np.zeros((n_agents, MAX_BLOCK_PROGRAM_LEN, 4), dtype=np.int16)
        if default_program is not None:
            L = min(default_program.shape[0], MAX_BLOCK_PROGRAM_LEN)
            progs[:, :L, :] = default_program[:L]
        return cls(
            programs=progs,
            regs=np.zeros((n_agents, NUM_REGS), dtype=np.float32),
            mem=np.zeros((n_agents, NUM_MEM_SLOTS), dtype=np.float32),
            subroutines=np.zeros((n_agents, MAX_SUBROUTINES, MAX_SUB_LEN, 4), dtype=np.int16),
            sub_lens=np.zeros((n_agents, MAX_SUBROUTINES), dtype=np.int16),
            last_costs=np.zeros(n_agents, dtype=np.float32),
        )

    def ensure_capacity(self, n_agents: int, default_program: np.ndarray | None = None) -> None:
        cur = self.programs.shape[0]
        if n_agents <= cur:
            return
        extra = n_agents - cur
        new_p = np.zeros((extra, MAX_BLOCK_PROGRAM_LEN, 4), dtype=np.int16)
        if default_program is not None:
            L = min(default_program.shape[0], MAX_BLOCK_PROGRAM_LEN)
            new_p[:, :L, :] = default_program[:L]
        self.programs = np.concatenate([self.programs, new_p], axis=0)
        self.regs = np.vstack([self.regs, np.zeros((extra, NUM_REGS), dtype=np.float32)])
        self.mem = np.vstack([self.mem, np.zeros((extra, NUM_MEM_SLOTS), dtype=np.float32)])
        self.subroutines = np.concatenate(
            [self.subroutines, np.zeros((extra, MAX_SUBROUTINES, MAX_SUB_LEN, 4), dtype=np.int16)], axis=0
        )
        self.sub_lens = np.vstack([self.sub_lens, np.zeros((extra, MAX_SUBROUTINES), dtype=np.int16)])
        self.last_costs = np.concatenate([self.last_costs, np.zeros(extra, dtype=np.float32)])


class BlockVM:
    """Batch numpy interpreter for agent block programs with physical energy accounting."""

    def __init__(self, budget: int = DEFAULT_STEP_BUDGET):
        self.budget = int(max(1, budget))

    def _sense_batch(
        self,
        sim: Any,
        matter: MatterDepositState,
        idx: np.ndarray,
        prop_ids: np.ndarray,
        dir_ids: np.ndarray,
    ) -> np.ndarray:
        """Vectorized/batch sensory readout for active agents."""
        a = sim.a
        w, h = int(sim.cfg.width), int(sim.cfg.height)
        n = len(idx)
        out = np.zeros(n, dtype=np.float32)

        ax = a["x"][idx].astype(np.int32)
        ay = a["y"][idx].astype(np.int32)
        dx = np.array([DIRS[int(d) % len(DIRS)][0] for d in dir_ids], dtype=np.int32)
        dy = np.array([DIRS[int(d) % len(DIRS)][1] for d in dir_ids], dtype=np.int32)
        tx = np.clip(ax + dx, 0, w - 1)
        ty = np.clip(ay + dy, 0, h - 1)
        tcells = ty * w + tx

        for k in range(n):
            i = int(idx[k])
            p = int(prop_ids[k]) % N_SENSE_PROPS
            tc = int(tcells[k])
            if p == SENSE_ENERGY:
                out[k] = float(a["energy"][i])
            elif p == SENSE_HEALTH:
                out[k] = float(a["health"][i])
            elif p == SENSE_TEMP:
                out[k] = float(matter.cell_temp[tc])
            elif p == SENSE_CARRIED_MASS:
                cids = a["inv_cid"][i]
                qtys = a["inv_qty"][i]
                valid = (cids >= 0) & (qtys > 0.0)
                out[k] = float(sum(sim.chem.mass(int(c)) * float(q) for c, q in zip(cids[valid], qtys[valid])))
            elif p == SENSE_CELL_BIO:
                out[k] = float(np.sum(sim.eco.bio[tc])) if hasattr(sim.eco, "bio") else 0.0
            elif p == SENSE_CELL_WASTE:
                out[k] = float(np.sum(sim.eco.waste_qty[tc])) if hasattr(sim.eco, "waste_qty") else 0.0
            elif p == SENSE_CELL_MATTER_MASS:
                out[k] = float(matter.cell_total_mass(tc, sim.chem))
            elif p == SENSE_CELL_MATTER_TEMP:
                out[k] = float(matter.cell_mean_temp(tc))
            elif p == SENSE_NEIGH_AGENTS:
                here = a["alive"] & (a["x"] == int(ax[k])) & (a["y"] == int(ay[k]))
                out[k] = float(max(0, int(np.sum(here)) - 1))
            elif p == SENSE_SIGNAL:
                out[k] = float(matter.cell_signal[tc])
        return out

    def run_batch(
        self,
        sim: Any,
        state: BlockAgentState,
        matter: MatterDepositState,
        idx: np.ndarray,
        *,
        eval_fn: Any = None,
    ) -> dict[int, dict[str, Any]]:
        """Execute up to `self.budget` block instructions per agent in `idx` deterministically.

        Returns {agent_idx: action_dict} compatible with Sim.step().
        """
        idx = np.asarray(idx, dtype=np.int32)
        matter._sim = sim
        n = len(idx)
        actions: dict[int, dict[str, Any]] = {}
        if n == 0:
            return actions

        a = sim.a
        w, h = int(sim.cfg.width), int(sim.cfg.height)
        bm = float(sim.cfg.base_metab)

        pc = np.zeros(n, dtype=np.int32)
        halted = np.zeros(n, dtype=bool)
        in_sub = np.zeros(n, dtype=bool)
        sub_id = np.zeros(n, dtype=np.int32)
        sub_pc = np.zeros(n, dtype=np.int32)
        ret_pc = np.zeros(n, dtype=np.int32)
        planned: list[dict[str, Any] | None] = [None] * n
        step_cost = np.zeros(n, dtype=np.float32)
        batch_heat = 0.0

        # Charge subroutine storage overhead once per decision
        for k in range(n):
            i = int(idx[k])
            total_sub_instr = int(np.sum(state.sub_lens[i]))
            if total_sub_instr > 0:
                # Storing a subroutine = keeping its bits: Landauer k_B T ln2 per bit,
                # one instruction word = 4 int16 arguments (64 bits) + opcode (8 bits).
                sc = total_sub_instr * _INSTR_BITS * LANDAUER_J_PER_BIT / joules_per_energy_unit(bm)
                paid = min(float(a["energy"][i]), sc)
                a["energy"][i] -= np.float32(paid)
                step_cost[k] += np.float32(paid)
                batch_heat += float(paid)

        for _ in range(self.budget):
            active_k = np.flatnonzero(~halted)
            if active_k.size == 0:
                break

            # Fetch instructions for active agents
            ops = np.zeros(active_k.size, dtype=np.int16)
            args = np.zeros((active_k.size, 3), dtype=np.int16)
            for pos, k in enumerate(active_k):
                i = int(idx[k])
                if in_sub[k]:
                    sid = int(sub_id[k]) % MAX_SUBROUTINES
                    spc = int(sub_pc[k])
                    if spc >= int(state.sub_lens[i, sid]):
                        in_sub[k] = False
                        pc[k] = ret_pc[k]
                if not in_sub[k]:
                    p_cur = int(pc[k])
                    if p_cur < 0 or p_cur >= MAX_BLOCK_PROGRAM_LEN:
                        halted[k] = True
                        ops[pos] = B_OPS["HALT"]
                        continue
                    instr = state.programs[i, p_cur]
                else:
                    instr = state.subroutines[i, int(sub_id[k]) % MAX_SUBROUTINES, int(sub_pc[k])]
                ops[pos] = instr[0]
                args[pos] = instr[1:4]

            # Batch SENSE where applicable
            sense_mask = ops == B_OPS["SENSE"]
            if np.any(sense_mask):
                s_pos = np.flatnonzero(sense_mask)
                s_idx = idx[active_k[s_pos]]
                s_vals = self._sense_batch(sim, matter, s_idx, args[s_pos, 1], args[s_pos, 2])
                for sp, val in zip(s_pos, s_vals):
                    k = active_k[sp]
                    i = int(idx[k])
                    cost = block_energy_cost(B_OPS["SENSE"], base_metab=bm)
                    if float(a["energy"][i]) >= cost:
                        a["energy"][i] -= np.float32(cost)
                        step_cost[k] += np.float32(cost)
                        batch_heat += float(cost)
                        dst_reg = int(args[sp, 0]) % NUM_REGS
                        state.regs[i, dst_reg] = np.float32(val)
                    else:
                        halted[k] = True
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1

            # Execute remaining instructions
            for pos, k in enumerate(active_k):
                if halted[k] or sense_mask[pos]:
                    continue
                i = int(idx[k])
                op = int(ops[pos])
                pa, pb, pc_arg = int(args[pos, 0]), int(args[pos, 1]), int(args[pos, 2])
                cell = int(a["y"][i]) * w + int(a["x"][i])

                if op == B_OPS["NOP"]:
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["HALT"]:
                    halted[k] = True
                    continue

                if op == B_OPS["IF"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    batch_heat += float(cost)
                    rval = float(state.regs[i, pa % NUM_REGS])
                    mode = pb % 4
                    cond = (
                        (mode == 0 and rval > 0.0)
                        or (mode == 1 and rval <= 0.0)
                        or (mode == 2 and rval > float(state.regs[i, 1]))
                        or (mode == 3 and rval < float(state.regs[i, 1]))
                    )
                    if cond and not in_sub[k]:
                        pc[k] = pc_arg % MAX_BLOCK_PROGRAM_LEN
                    else:
                        if in_sub[k]:
                            sub_pc[k] += 1
                        else:
                            pc[k] += 1
                    continue

                if op == B_OPS["REMEMBER"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    batch_heat += float(cost)
                    state.mem[i, pa % NUM_MEM_SLOTS] = state.regs[i, pb % NUM_REGS]
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["RECALL"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    batch_heat += float(cost)
                    state.regs[i, pb % NUM_REGS] = state.mem[i, pa % NUM_MEM_SLOTS]
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["CALL"]:
                    sid = pa % MAX_SUBROUTINES
                    if int(state.sub_lens[i, sid]) <= 0 or in_sub[k]:
                        pc[k] += 1
                        continue
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    batch_heat += float(cost)
                    in_sub[k] = True
                    sub_id[k] = sid
                    sub_pc[k] = 0
                    ret_pc[k] = pc[k] + 1
                    continue

                if op == B_OPS["EMIT"]:
                    cost = block_energy_cost(op, pa, pb, pc_arg, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    batch_heat += float(cost)
                    sig = int(pa) if pa != 0 else 1
                    matter.cell_signal[cell] = sig
                    # Broadcast a motif slice from the agent's program
                    start = int(pb) % max(1, MAX_BLOCK_PROGRAM_LEN - 4)
                    matter.cell_signal_motif[cell] = state.programs[i, start : start + 4].copy()
                    matter.cell_signal_sender[cell] = i
                    matter.cell_signal_tick[cell] = int(getattr(sim, "tick", 0))
                    state.total_emit_calls += 1
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["EVAL"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    batch_heat += float(cost)
                    state.total_eval_calls += 1
                    if eval_fn is not None:
                        res_dict = eval_fn(sim, np.array([i], dtype=np.int32))
                        planned[k] = res_dict.get(i, dict(act=A_IDLE))
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["RELEASE"]:
                    # Deposit from inventory slot (or cid) into cell MatterLayer
                    cargo = inv.contents(a, i)
                    if cargo:
                        cids_held = sorted(cargo.keys())
                        cid = cids_held[pa % len(cids_held)]
                        req_q = max(0.1, float(abs(pb) if pb != 0 else 1.0))
                        qty = min(req_q, cargo[cid])
                        m_rel = qty * float(sim.chem.mass(cid))
                        cost = block_energy_cost(op, base_metab=bm, mass=m_rel)
                        if float(a["energy"][i]) >= cost and qty > 0.0:
                            a["energy"][i] -= np.float32(cost)
                            step_cost[k] += np.float32(cost)
                            batch_heat += float(cost)
                            # Find temperature of carried cid
                            slot_mask = a["inv_cid"][i] == cid
                            t_car = float(np.mean(matter.inv_temp[i][slot_mask])) if np.any(slot_mask) else float(matter.cell_temp[cell])
                            removed = inv.remove(a, i, cid, qty)
                            if removed > 0.0:
                                deposited = matter.deposit(cell, cid, removed, t_car, sim.chem)
                                if deposited < removed:
                                    # Return undeposited remainder to preserve mass strictly
                                    inv.add(a, i, cid, removed - deposited)
                                else:
                                    state.total_release_calls += 1
                                if deposited > 0.0 and matter.matter_layer is not None and hasattr(sim, "body_boundary"):
                                    atoms_cid = np.bincount(sim.chem.graph(int(cid))[0], minlength=sim.cfg.n_elements).astype(np.float64)
                                    sim.body_boundary[:sim.cfg.n_elements] -= atoms_cid * float(deposited)
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["APPLY_HEAT"]:
                    # Transfer thermal energy from agent store to a liftable/ignitable hot parcel
                    # (split off into its own slot with its own temperature, conserving mass & energy).
                    req_e_per_m = max(0.0, float(abs(pb) if pb != 0 else 1))
                    pm = float(getattr(getattr(sim, "eco", None), "parcel_moles", 0.0) or 0.0)
                    if pm <= 0.0:
                        pm = 1.0
                    climate_state = getattr(sim, "climate_state", None)
                    tpd = max(1, int(getattr(sim.cfg, "ticks_per_day", TICKS_PER_DAY)))
                    dt_s = 86400.0 / float(tpd)
                    ox_cid = getattr(sim.chem, "ox_cid", None)
                    # Prefer deposited matter in cell; fallback to carried slot 0
                    c_mask = (matter.cm_cid[cell] >= 0) & (matter.cm_qty[cell] > 0.0)
                    if np.any(c_mask):
                        active_slots = np.flatnonzero(c_mask)
                        s0 = int(active_slots[pa % len(active_slots)])
                        cid = int(matter.cm_cid[cell, s0])
                        qty = float(matter.cm_qty[cell, s0])
                        carry_cap = float(genetics.trait(a["genome"][i], G_CARRY))
                        if pm > 1.0:
                            mass_per_parcel_kg = max(1e-9, float(sim.chem.mass(cid)) * (pm / 1000.0))
                            max_handle_qty = min(carry_cap, BODY_MASS_KG / mass_per_parcel_kg)
                        else:
                            max_handle_qty = carry_cap
                        handled_qty = min(qty, max_handle_qty)
                        m_handled = handled_qty * float(sim.chem.mass(cid))
                        dE = min(float(a["energy"][i]) * 0.5, req_e_per_m * m_handled)
                        if dE > 0.0 and handled_qty > 0.0:
                            qty_heat = handled_qty
                            route = fire_route(sim.chem, cid, int(ox_cid)) if (ox_cid is not None and int(ox_cid) >= 0 and cid != int(ox_cid)) else None
                            if route is not None and (pm > 1.0 or climate_state is not None):
                                e_j = dE * joules_per_energy_unit(bm)
                                t_air_k = float(climate_state.T_air_K[cell]) if climate_state is not None else float(T_REF_K)
                                atoms_f, _ = sim.chem.graph(cid)
                                cp_mol = cp_from_atoms(len(atoms_f))
                                # Use 1.0 s (SI unit of Eyring rate s^-1) as the ignition pulse so the
                                # heated parcel reaches self-sustaining combustion within the tick.
                                ig = parcel_ignition(
                                    e_j,
                                    handled_qty * pm,
                                    t_air_k,
                                    float(route["Ea_J_mol"]),
                                    float(route["dH_J_mol"]),
                                    cp_mol,
                                    1.0,
                                )
                                if float(ig["n_p_mol"]) > 0.0:
                                    qty_heat = min(handled_qty, float(ig["n_p_mol"]) / pm)

                            cp = compound_heat_capacity(sim.chem, cid)
                            free_slots = [s for s in range(4) if matter.cm_cid[cell, s] < 0 or matter.cm_qty[cell, s] <= 0.0]
                            if qty_heat < qty - 1e-9 and free_slots:
                                rem_f32 = float(np.float32(qty - qty_heat))
                                split_qty = qty - rem_f32
                                if split_qty > 0.0 and rem_f32 > 1e-9:
                                    s_hot = free_slots[0]
                                    t_old = float(matter.cm_temp[cell, s0])
                                    coh_old = float(matter.cm_cohesion[cell, s0])
                                    matter.cm_qty[cell, s0] = np.float32(rem_f32)
                                    matter.cm_cid[cell, s_hot] = cid
                                    matter.cm_qty[cell, s_hot] = np.float32(split_qty)
                                    matter.cm_cohesion[cell, s_hot] = np.float32(coh_old)
                                    dT = dE / max(split_qty * cp, 1e-6)
                                    matter.cm_temp[cell, s_hot] = np.float32(t_old + dT)
                                else:
                                    dT = dE / max(qty * cp, 1e-6)
                                    matter.cm_temp[cell, s0] = np.float32(float(matter.cm_temp[cell, s0]) + dT)
                            else:
                                dT = dE / max(qty * cp, 1e-6)
                                matter.cm_temp[cell, s0] = np.float32(float(matter.cm_temp[cell, s0]) + dT)
                            a["energy"][i] -= np.float32(dE)
                            step_cost[k] += np.float32(dE)
                            batch_heat += float(dE)
                            state.total_heat_calls += 1
                    else:
                        for s in range(INV_SLOTS):
                            cid = int(a["inv_cid"][i, s])
                            qty = float(a["inv_qty"][i, s])
                            if cid >= 0 and qty > 0.0:
                                m_tot = qty * float(sim.chem.mass(cid))
                                dE = min(float(a["energy"][i]) * 0.5, req_e_per_m * m_tot)
                                if dE > 0.0:
                                    cp = compound_heat_capacity(sim.chem, cid)
                                    dT = dE / max(qty * cp, 1e-6)
                                    a["energy"][i] -= np.float32(dE)
                                    step_cost[k] += np.float32(dE)
                                    batch_heat += float(dE)
                                    matter.inv_temp[i, s] = np.float32(float(matter.inv_temp[i, s]) + dT)
                                    state.total_heat_calls += 1
                                break
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["COMBINE"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    cargo = inv.contents(a, i)
                    if cargo and float(a["energy"][i]) >= cost:
                        cids = sorted(cargo.keys())
                        t_cell = float(matter.cell_temp[cell])
                        rxns = sim.chem.candidate_reactions(cids, sim.rng, join_trials=3, exchange=True)
                        for rxn in rxns:
                            if all(cargo.get(rc, 0.0) >= rq for rc, rq in rxn.consumes.items()):
                                e_in = min(float(a["energy"][i]) - cost, max(0.0, float(rxn.barrier) + max(0.0, float(rxn.dG))))
                                res = sim.chem.react(cargo, rxn, e_in, T=t_cell)
                                if res.ok:
                                    a["energy"][i] -= np.float32(cost + e_in)
                                    a["energy"][i] += np.float32(res.released)
                                    step_cost[k] += np.float32(cost + e_in)
                                    batch_heat += float(cost) + float(res.heat)
                                    for rc, rq in rxn.consumes.items():
                                        inv.remove(a, i, rc, float(rq))
                                    for pc_id, pq in res.produced.items():
                                        inv.add(a, i, int(pc_id), float(pq))
                                    matter.cell_temp[cell] = np.float32(
                                        t_cell + float(res.heat) / max(matter.cell_heat_capacity_J_K(), 1e-9))
                                    state.total_combine_calls += 1
                                    break
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["TAKE"]:
                    # First try picking up from MatterDepositState (preserving temperature!)
                    c_mask = (matter.cm_cid[cell] >= 0) & (matter.cm_qty[cell] > 0.0)
                    if np.any(c_mask):
                        s0 = int(np.flatnonzero(c_mask)[0])
                        cid = int(matter.cm_cid[cell, s0])
                        req_q = max(0.1, float(abs(pb) if pb != 0 else 1.0))
                        m_req = min(req_q, float(matter.cm_qty[cell, s0])) * float(sim.chem.mass(cid))
                        cost = block_energy_cost(op, base_metab=bm, mass=m_req)
                        if float(a["energy"][i]) >= cost:
                            taken, t_taken = matter.pickup(cell, cid, req_q)
                            if taken > 0.0:
                                added = inv.add(a, i, cid, taken)
                                if added < taken:
                                    matter.deposit(cell, cid, taken - added, t_taken, sim.chem)
                                if added > 0.0:
                                    a["energy"][i] -= np.float32(cost)
                                    step_cost[k] += np.float32(cost)
                                    batch_heat += float(cost)
                                    if matter.matter_layer is not None and hasattr(sim, "body_boundary"):
                                        atoms_cid = np.bincount(sim.chem.graph(int(cid))[0], minlength=sim.cfg.n_elements).astype(np.float64)
                                        sim.body_boundary[:sim.cfg.n_elements] += atoms_cid * float(added)
                                    slot_mask = a["inv_cid"][i] == cid
                                    if np.any(slot_mask):
                                        matter.inv_temp[i, slot_mask] = np.float32(t_taken)
                        if in_sub[k]:
                            sub_pc[k] += 1
                        else:
                            pc[k] += 1
                        continue
                    # Otherwise emit A_HARVEST for Sim resolution
                    target = ("bio", 0) if (pa % 2 == 0) else ("elem", pa % sim.cfg.n_elements)
                    planned[k] = dict(act=A_HARVEST, target=target, qty=float(max(1, abs(pb))))
                    halted[k] = True
                    continue

                if op == B_OPS["MOVE"]:
                    d_idx = (pa % 4) + 1
                    dvec = DIRS[d_idx]
                    planned[k] = dict(act=A_MOVE, dir=dvec)
                    halted[k] = True
                    continue

                if op == B_OPS["CONSUME"]:
                    cargo = inv.contents(a, i)
                    if cargo:
                        cids_held = sorted(cargo.keys())
                        cid = cids_held[pa % len(cids_held)]
                        qty = min(cargo[cid], float(max(1, abs(pb))))
                        planned[k] = dict(act=A_CONSUME, cid=cid, qty=qty)
                    else:
                        planned[k] = dict(act=A_IDLE)
                    halted[k] = True
                    continue

                if op == B_OPS["OFFER"]:
                    planned[k] = dict(act=A_IDLE)
                    if eval_fn is not None:
                        res_dict = eval_fn(sim, np.array([i], dtype=np.int32))
                        cand = res_dict.get(i, dict(act=A_IDLE))
                        if cand.get("act") == A_OFFER:
                            planned[k] = cand
                    halted[k] = True
                    continue

        self.last_batch_heat = float(batch_heat)
        for k in range(n):
            i = int(idx[k])
            state.last_costs[i] = step_cost[k]
            actions[i] = planned[k] if planned[k] is not None else dict(act=A_IDLE)

        return actions


# ---------------- Evolution, Imitation, and Compression ----------------

# Mutation operator weights: one germline mutation event per birth, with the three
# edit kinds equally likely (insert / delete / replace). These are the *operator*
# of the evolutionary process, not a physical claim about the world; they are equal
# because nothing in the physics favours one edit kind over another.
P_INSERT: float = 1.0 / 3.0
P_DELETE: float = 1.0 / 3.0
P_REPLACE: float = 1.0 - P_INSERT - P_DELETE


def mutate_program(
    prog: np.ndarray,
    rng: np.random.Generator,
    *,
    p_insert: float = P_INSERT,
    p_delete: float = P_DELETE,
    p_replace: float = P_REPLACE,
) -> np.ndarray:
    """Mutate a block program via insert, delete, or replace; deterministic from rng."""
    out = np.array(prog, dtype=np.int16, copy=True)
    L = out.shape[0]
    active = [idx for idx in range(L) if out[idx, 0] != B_OPS["NOP"]]
    if not active:
        active_len = 0
    else:
        active_len = active[-1] + 1

    r = float(rng.random())
    valid_ops = [v for k, v in B_OPS.items() if k != "NOP"]

    if r < p_insert and active_len < L:
        pos = int(rng.integers(0, active_len + 1))
        out[pos + 1 :] = out[pos:-1]
        op = int(valid_ops[int(rng.integers(len(valid_ops)))])
        out[pos] = [op, int(rng.integers(0, 8)), int(rng.integers(0, 8)), int(rng.integers(0, L))]
    elif r < p_insert + p_delete and active_len > 1:
        pos = int(rng.integers(0, active_len))
        out[pos:-1] = out[pos + 1 :]
        out[-1] = [B_OPS["NOP"], 0, 0, 0]
    else:
        pos = int(rng.integers(0, max(1, active_len)))
        op = int(valid_ops[int(rng.integers(len(valid_ops)))])
        out[pos] = [op, int(rng.integers(0, 8)), int(rng.integers(0, 8)), int(rng.integers(0, L))]
    return out


def crossover_programs(prog_a: np.ndarray, prog_b: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Single-point crossover between two parent block programs."""
    L = min(prog_a.shape[0], prog_b.shape[0])
    cut = int(rng.integers(1, max(2, L)))
    child = np.zeros_like(prog_a)
    child[:cut] = prog_a[:cut]
    child[cut:L] = prog_b[cut:L]
    return child


def imitate_neighbor_motif(
    sim: Any,
    state: BlockAgentState,
    matter: MatterDepositState,
    agent_idx: int,
    rng: np.random.Generator,
) -> bool:
    """Copy an emitted subroutine motif from the agent's cell into its subroutine table with energy cost."""
    w = int(sim.cfg.width)
    cell = int(sim.a["y"][agent_idx]) * w + int(sim.a["x"][agent_idx])
    motif = matter.cell_signal_motif.get(cell)
    sender = matter.cell_signal_sender.get(cell, -1)
    if motif is None or sender == agent_idx:
        return False
    if int(matter.cell_signal_tick[cell]) != int(getattr(sim, "tick", 0)):
        return False  # the broadcast has expired; nothing to copy
    # Copying the motif costs its information: Landauer per bit of the instruction words.
    cost = float(np.asarray(motif).size * 16) * LANDAUER_J_PER_BIT / joules_per_energy_unit(
        float(sim.cfg.base_metab))
    if float(sim.a["energy"][agent_idx]) < cost:
        return False
    sim.a["energy"][agent_idx] -= np.float32(cost)

    # Place into an empty subroutine slot (or overwrite random slot)
    lens = state.sub_lens[agent_idx]
    empty = np.flatnonzero(lens == 0)
    sid = int(empty[0]) if empty.size > 0 else int(rng.integers(MAX_SUBROUTINES))
    mlen = min(len(motif), MAX_SUB_LEN)
    state.subroutines[agent_idx, sid, :, :] = 0
    state.subroutines[agent_idx, sid, :mlen, :] = motif[:mlen]
    state.sub_lens[agent_idx, sid] = np.int16(mlen)
    state.total_imitate_calls += 1
    return True


def compress_repeated_motifs(
    state: BlockAgentState,
    agent_idx: int,
    motif_len: int = 2,
) -> int | None:
    """Compress a repeated subsequence in agent's program into a subroutine + CALL(sub_id).

    Returns the allocated subroutine id if compression occurred, else None.
    """
    prog = state.programs[agent_idx]
    L = prog.shape[0]
    counts: dict[bytes, list[int]] = {}
    for s in range(L - motif_len + 1):
        sl = prog[s : s + motif_len]
        if np.all(sl[:, 0] == B_OPS["NOP"]) or np.any(sl[:, 0] == B_OPS["CALL"]):
            continue
        key = np.ascontiguousarray(sl, dtype=np.int16).tobytes()
        positions = counts.setdefault(key, [])
        if not positions or s >= positions[-1] + motif_len:
            positions.append(s)

    best_key, best_pos = None, []
    for key, pos_list in counts.items():
        if len(pos_list) >= 2 and len(pos_list) > len(best_pos):
            best_key, best_pos = key, pos_list
    if best_key is None:
        return None

    empty = np.flatnonzero(state.sub_lens[agent_idx] == 0)
    if empty.size == 0:
        return None
    sid = int(empty[0])
    motif_arr = np.frombuffer(best_key, dtype=np.int16).reshape(motif_len, 4)
    state.subroutines[agent_idx, sid, :motif_len] = motif_arr
    state.sub_lens[agent_idx, sid] = np.int16(motif_len)

    # Replace occurrences with CALL(sid) + NOPs
    for p in best_pos:
        prog[p] = [B_OPS["CALL"], sid, 0, 0]
        for j in range(1, motif_len):
            prog[p + j] = [B_OPS["NOP"], 0, 0, 0]
    return sid


# ---------------- Program statistics (the journal the bridge can quote) ----------------

def active_length(prog: np.ndarray) -> int:
    """Number of instructions before the first HALT/NOP run that ends the program."""
    ops = np.asarray(prog)[:, 0]
    n = 0
    for op in ops:
        if int(op) in (B_OPS["NOP"], B_OPS["HALT"]):
            break
        n += 1
    return n


def program_signature(prog: np.ndarray) -> str:
    """Short hash of the *active* part of a program (trailing NOP padding ignored)."""
    n = max(1, active_length(prog))
    return program_hash(np.asarray(prog, dtype=np.int16)[:n])


def describe_program(prog: np.ndarray, max_instr: int = 8) -> str:
    """Human-readable listing, e.g. ``SENSE(0,4,0) -> IF(0,0,3) -> TAKE(0,4,0) -> HALT``."""
    out = []
    for row in np.asarray(prog)[:max_instr]:
        op, a, b, c = (int(x) for x in row[:4])
        name = B_OP_NAMES.get(op, "?")
        if op in (B_OPS["NOP"], B_OPS["HALT"]):
            out.append(name)
            break
        out.append(f"{name}({a},{b},{c})")
    return " -> ".join(out)


def subsequence_counts(prog: np.ndarray, min_len: int = 2, max_len: int = 3) -> dict[tuple[int, ...], int]:
    """Counts of contiguous opcode subsequences (length min_len..max_len) in the active part."""
    n = active_length(prog)
    ops = [int(x) for x in np.asarray(prog)[:n, 0]]
    counts: dict[tuple[int, ...], int] = {}
    for L in range(min_len, max_len + 1):
        for s in range(0, n - L + 1):
            key = tuple(ops[s : s + L])
            counts[key] = counts.get(key, 0) + 1
    return counts


def sequence_name(seq: tuple[int, ...]) -> str:
    return ">".join(B_OP_NAMES.get(int(op), "?") for op in seq)
