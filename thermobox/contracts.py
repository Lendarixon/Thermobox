"""Thermobox contracts: shared constants, array layouts, interfaces.

SOURCE OF TRUTH for all modules. Workers must not change this file.
All state is numpy arrays (struct-of-arrays). Elements are compounds too:
compound id c in [0, E) is the pure element c (single-atom "molecule").
"""
from __future__ import annotations
import numpy as np
from dataclasses import dataclass

# ---------------- global constants ----------------
N_GENES = 16            # genes per genome
GENE_BITS = 8           # bits per gene -> genome stored as uint8[N, 16]; gene value 0..255
MEM_SLOTS = 32          # knowledge slots per agent
MEM_WAYS = 4            # 4-way associative: 8 sets x 4 ways
MEM_SETS = MEM_SLOTS // MEM_WAYS
INV_SLOTS = 8           # inventory slots per agent
CELL_WASTE_SLOTS = 4    # pollutant compound slots per cell
MAX_ELEMENTS = 16
MIN_ELEMENTS = 8
MAX_ATOMS = 12          # atoms per compound graph
MAX_VALENCE = 4

# gene indices (genome[:, g] / 255.0 -> 0..1 raw; module converts to trait)
G_ASSIM, G_PERCEPT, G_MEMCAP, G_LEARN, G_TIMEPREF, G_RISK, G_TRUST, G_AGGR, \
    G_STRENGTH, G_FECUND, G_METAB, G_SPEED, G_TOXRES, G_CARRY, G_SOCIAL, G_LONGEV = range(16)
GENE_NAMES = ["assim", "percept", "memcap", "learn", "timepref", "risk", "trust", "aggr",
              "strength", "fecund", "metab", "speed", "toxres", "carry", "social", "longev"]

# action ids (agent chooses one per turn)
(A_IDLE, A_MOVE, A_HARVEST, A_REACT, A_OFFER, A_ACCEPT, A_STORE, A_CONSUME,
 A_INVEST, A_EXPLORE, A_SEIZE, A_IMITATE, A_REST, A_MATE, A_TELL) = range(15)
N_ACTIONS = 15

# knowledge kinds (slot field `kind`)
(K_EMPTY, K_EPISODE, K_CLASS, K_PROP, K_PLACE, K_TRUST, K_DANGER, K_PRICE, K_RECIPE) = range(9)
N_KINDS = 9

# derived compound properties (vector of PROP_DIM floats, all computed from graph)
P_ENERGY_YIELD, P_TOXICITY, P_NUTRITION, P_DENSITY, P_HARDNESS, P_STABILITY, P_THRESHOLD, P_RETENTION, P_POWER, P_DEFENSE = range(10)
PROP_DIM = 10
PROP_NAMES = ["energy_yield", "toxicity", "nutrition", "density", "hardness", "stability",
              "threshold", "retention", "power", "defense"]
# P_THRESHOLD = nonlinearity switch point; P_RETENTION = state-holding (hysteresis) strength.


@dataclass
class WorldConfig:
    seed: int = 1
    width: int = 48
    height: int = 48
    n_elements: int = 10
    n_agents: int = 2000
    max_agents: int = 20000
    ticks_per_day: int = 24          # agent lifetime ~ 40-60 "days"
    base_metab: float = 1.0          # exergy cost per tick at gene-neutral
    # feature flags for the layered world model (all default OFF; a layer ships ON only if its gates pass)
    geography: bool = False          # terrain.generate_planet drives capacity/roughness/minerals/movement cost
    modifiers: bool = False          # modifiers.ModifierStack: effective trait = gene base x context multipliers; wear -> lifespan
    matter_effects: bool = False     # matter_effects: property->effect law on move/carry/store/harvest/defend
    info_channels: bool = False      # channels: costly, noisy, private-lexicon information transfer instead of exact slot swap
    sexes: bool = False              # sexgen/social: sex locus, expression, mate choice, competence profile
    discovery_metrics: bool = False  # discovery.DiscoveryTracker metrics + deception ledger
    physics: bool = False
    pool: bool = False
    soil: bool = False
    planet: bool = False
    tribes: bool = False
    climate: bool = False            # climate.ClimateState: atmospheric gas columns, wind, water cycle, lightning, fire
    chem_barrier: str = "legacy"    # "legacy" formula or "bonds" (transition-state barrier, docs/KINETICS_DESIGN.md)
    chem_canonical: str = "legacy"  # "legacy" or "fast" (thermobox/canon_fast.py)
    chem_elements: str = "random"   # "random" (default) or "real" (thermobox/data/real_elements.json)
    decider: str = "legacy"  # "legacy" (sim._choose) or "energy" (decide_energy.choose)
    body_model: str = "off"  # opt-in conserved elemental bodies; legacy state stays unchanged
    thermodynamics: str = "legacy"  # persisted world choice; old configs remain legacy
    established_population: bool = False  # initial condition: inherited local-food intake
    blocks: bool = False             # primitive-block action programs (thermobox/blocks.py) replace the fixed action list
    dtype = np.float32

    def __getstate__(self):
        # Explicitly omit default-off metadata from legacy checkpoint projection.
        state = self.__dict__.copy()
        if not state.get('blocks', False):
            state.pop('blocks', None)
        if state.get('body_model', 'off') == 'off':
            state.pop('body_model', None)
        if state.get('thermodynamics', 'legacy') == 'legacy':
            state.pop('thermodynamics', None)
        if not state.get('established_population', False):
            state.pop('established_population', None)
        if not state.get('climate', False):
            state.pop('climate', None)
        return state

    def __setstate__(self, state):
        self.__dict__.update(state)
        for name, default in (('blocks', False), ('body_model', 'off'),
                              ('thermodynamics', 'legacy'), ('established_population', False),
                              ('climate', False)):
            if name not in self.__dict__:
                setattr(self, name, default)


# ---------------- agent arrays (the only agent state) ----------------
AGENT_FIELDS = {
    # name: (dtype, trailing shape)
    "alive": (np.bool_, ()),
    "is_player": (np.bool_, ()),
    "id": (np.int64, ()),               # unique, monotone
    "parent": (np.int64, ()),
    "born": (np.int32, ()),             # tick of birth
    "x": (np.int16, ()), "y": (np.int16, ()),
    "energy": (np.float32, ()),         # free exergy store
    "health": (np.float32, ()),         # 0..1, toxin damage lowers
    "genome": (np.uint8, (N_GENES,)),
    "inv_cid": (np.int32, (INV_SLOTS,)),   # -1 empty
    "inv_qty": (np.float32, (INV_SLOTS,)),
    "inv_age": (np.float32, (INV_SLOTS,)), # spoilage clock (entropy)
    "sat": (np.float32, (MAX_ELEMENTS,)),  # per-element consumption recency -> marginal utility
    # knowledge cache (4-way associative, MEM_SLOTS slots)
    "m_kind": (np.int8, (MEM_SLOTS,)),
    "m_subj": (np.int32, (MEM_SLOTS,)),    # subject id (compound id / cell index / agent id)
    "m_val": (np.float32, (MEM_SLOTS, 3)), # value vector (meaning depends on kind)
    "m_conf": (np.float32, (MEM_SLOTS,)),
    "m_stamp": (np.int32, (MEM_SLOTS,)),   # tick written/last reinforced
    "m_src": (np.int64, (MEM_SLOTS,)),     # source agent id (-1 self/observed)
    "m_hops": (np.int8, (MEM_SLOTS,)),     # retelling count
    # L2: small linear models  prop_hat = W @ features(compound) + b, one per agent
    "l2_w": (np.float32, (PROP_DIM, 8)),
    "l2_b": (np.float32, (PROP_DIM,)),
    "last_action": (np.int8, ()),
    "attacked_by": (np.int64, ()),         # last attacker id (-1 none)
    "kills": (np.int16, ()), "age_ticks": (np.int32, ()),
    # delegation rules (player only meaningful)
    "wealth_peak": (np.float32, ()),
}


BODY_FIELDS = {
    "body": (np.float64, (MAX_ELEMENTS,)),
    "body_gene": (np.uint8, ()),
    "body_birth": (np.float64, (MAX_ELEMENTS,)),
    "body_m_cid": (np.int32, (MEM_SLOTS,)),
    "body_m_recipe": (np.int32, (MEM_SLOTS,)),  # -1 nutrient primitive; otherwise witnessed route id
    "body_m_atoms": (np.float32, (MEM_SLOTS, MAX_ELEMENTS)),
    "body_m_net": (np.float32, (MEM_SLOTS,)),
    "body_m_work": (np.float32, (MEM_SLOTS,)),
    "body_m_conf": (np.float32, (MEM_SLOTS,)),
    "body_m_stamp": (np.int32, (MEM_SLOTS,)),
}


def alloc_agents(n: int, *, body_model="off") -> dict[str, np.ndarray]:
    if body_model not in ("off", "chnops_v1"):
        raise ValueError("unknown body_model")
    # Operational preflight, never a population rule or a silent count clamp.
    # A physically derived cohort can exceed this computer's memory by orders
    # of magnitude. Reject before touching arrays rather than exhausting RAM.
    if body_model != 'off':
        import ctypes
        import os
        fields = {**AGENT_FIELDS, **BODY_FIELDS}
        required_bytes = n * sum(np.dtype(dt).itemsize * int(np.prod(shape)) for dt, shape in fields.values())
        if os.name == 'nt':
            class MemoryStatus(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                    (key, ctypes.c_ulonglong) for key in ('total', 'available', 'page_total', 'page_available',
                                                          'virtual_total', 'virtual_available', 'extended')]
            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            available = status.available if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
        else:
            try:
                available = os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
            except (ValueError, AttributeError):
                available = None
        if available is not None and required_bytes > available:
            raise MemoryError('physical cohort needs %d bytes for %d agent slots; available RAM %d bytes. '
                              'No fitted population clamp was applied.' % (required_bytes, n, available))
    a = {}
    for k, (dt, shp) in AGENT_FIELDS.items():
        a[k] = np.zeros((n,) + shp, dtype=dt)
    a["inv_cid"][:] = -1
    a["m_conf"][:] = 0.0
    a["attacked_by"][:] = -1
    a["parent"][:] = -1
    a["m_src"][:] = -1
    if body_model != "off":
        for k, (dt, shp) in BODY_FIELDS.items():
            a[k] = np.zeros((n,) + shp, dtype=dt)
        a["body_m_cid"][:] = -1
        a["body_m_recipe"][:] = -1
    return a


# ---------------- chemistry interface (module: chem.py) ----------------
# A compound graph is canonical tuple:  (atoms, bonds)
#   atoms: tuple of element ids sorted by canonical order
#   bonds: tuple of (i, j, order) i<j, order in 1..3
# ChemDB interns graphs -> compound id (int). Elements occupy ids 0..E-1 (atoms=(e,), bonds=()).
class ChemAPI:
    """Implemented by thermobox.chem.Chem. Signatures are the contract."""
    n_elements: int
    elem_mass: np.ndarray          # float32[E]
    elem_valence: np.ndarray       # int8[E]
    elem_eneg: np.ndarray          # float32[E]
    elem_rarity: np.ndarray        # float32[E]

    def intern(self, atoms: tuple, bonds: tuple) -> int: ...
    def graph(self, cid: int) -> tuple: ...
    def mass(self, cid: int) -> float: ...                 # sum of atom masses (conserved)
    def formation_energy(self, cid: int) -> float: ...     # fixed formula from graph (bond energies)
    def properties(self, cid: int) -> np.ndarray: ...      # float32[PROP_DIM], computed from graph
    def features(self, cid: int) -> np.ndarray: ...        # float32[8], smooth structural features
    def candidate_reactions(self, cids: list, rng) -> list: ...   # list of Reaction
    def react(self, reactants: dict, rxn, energy_in: float, catalyst: int | None) -> "ReactionResult": ...
    n_compounds: int


@dataclass
class Reaction:
    consumes: dict       # cid -> int count
    produces: dict       # cid -> int count
    dG: float            # products formation energy - reactants (negative = releases)
    barrier: float       # activation energy cost
    catalysts: tuple = ()


@dataclass
class ReactionResult:
    ok: bool
    produced: dict       # cid -> count
    consumed: dict
    released: float      # exergy released (>=0) after paying barrier; heat dissipated is separate
    heat: float          # entropy loss (dissipated), >=0
    # INVARIANT: sum(mass consumed)==sum(mass produced); energy_in + dG_released_total == released_to_actor + heat


# ---------------- ecology interface (ecology.py) ----------------
# Cell arrays: stock[C,E] element stock (float32), cap[C,E] carrying capacity,
# waste_cid[C,CELL_WASTE_SLOTS] int32, waste_qty[C,CELL_WASTE_SLOTS] float32,
# bio[C,2] float32 (plants, grazers densities, Lotka-Volterra), terrain[C] int8
# C = width*height, cell index = y*width + x. Neighbors: 4-connected, wrap OFF.

# ---------------- market interface (market.py) ----------------
# Local pairwise auctions: for every cell, agents who chose A_OFFER/A_ACCEPT are paired.
# Order: bid/ask per good derived from marginal utility. No money. Trade is barter of
# (give_cid, give_qty) for (get_cid, get_qty); executed only if both agents' own
# valuation (from beliefs) says gain. Returns arrays of executed trades for metrics.
# trade log row: (tick, cell, a_id, b_id, a_gives_cid, a_gives_qty, b_gives_cid, b_gives_qty)

# ---------------- simulation step order (sim.py) ----------------
# 1 ecology.step  2 pick ~1/N_deciders_fraction of agents to decide (each agent decides every
#   `decide_period` ticks, staggered)  3 deciders choose action by utility on beliefs (+noise)
# 4 resolve actions: move, harvest, react, trade(market), seize(violence), store/consume
# 5 metabolism + toxicity + spoilage  6 deaths  7 births  8 knowledge decay lazy/L3 upkeep
# 9 metrics snapshot every K ticks.

# ---------------- metrics (metrics.py) ----------------
METRIC_KEYS = [
    "tick", "n_alive", "mass_total", "mass_drift", "energy_total", "energy_balance_err",
    "n_compounds", "assembly_max", "new_classes_window", "gini_energy", "price_cv_cells",
    "deaths_violence_frac", "deaths_total", "births", "pollution_index", "belief_accuracy",
    "novelty_spread_ticks", "gene_diversity", "most_traded_share", "mean_age",
]
