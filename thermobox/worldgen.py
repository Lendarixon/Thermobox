"""Consistent generated worlds and physical resource bounds.

Photon fixation, actual intake work/return, body maintenance and finite
CHNOPS inventories replace the former fitted capture efficiency. These are
resource bounds, not a calibrated prediction of foraging or equilibrium.
"""

from __future__ import annotations

import numpy as np

from .contracts import G_METAB, WorldConfig

SIZES: dict[str, tuple[int, int]] = {
    "small": (32, 32),
    "medium": (48, 48),
    "large": (64, 64),
}

# Founding cohort per map size: a declared INITIAL CONDITION bounded by this computer (like the map size),
# not a fit. The physical capacity (carrying_capacity) of a 1-km-cell planet patch is tens of millions of
# human-scale organisms; the founders start far below it and grow only by physical fission.
FOUNDERS: dict[str, int] = {"small": 100, "medium": 300, "large": 600}
MAX_AGENTS_PER_FOUNDER = 8

NEUTRAL_BYTE = 128  # gene-neutral genome byte; trait ~= range midpoint

def _neutral_row() -> np.ndarray:
    return np.full(16, NEUTRAL_BYTE, dtype=np.uint8)


def base_config(seed: int, size: str = "medium") -> WorldConfig:
    """Default-physics config for a size (n_agents left at 0)."""
    if size not in SIZES:
        raise ValueError("size must be one of %s" % sorted(SIZES))
    width, height = SIZES[size]
    return WorldConfig(
        seed=seed, width=width, height=height, n_elements=9,
        decider="energy", chem_elements="real", chem_canonical="fast",
        geography=True, body_model="chnops_v1", thermodynamics="formation",
        established_population=True, n_agents=0, max_agents=1,
    )


def carrying_capacity(cfg: WorldConfig) -> dict:
    """Physical upper bound, without a fitted foraging/capture coefficient.

    Predicts full resource capture. Realized equilibrium must be measured;
    this function cannot infer private decisions or future nutrient recycling.
    Element supply is a finite stock, not an invented weathering flux. Reserve
    birth atoms plus turnover over the two decision intervals needed to harvest
    and ingest replacements. Thereafter emitted atoms can recycle; the reserve
    is a startup constraint, not a claimed perpetual external source.
    """
    from copy import deepcopy
    from . import genetics, producers
    from .sim import Sim

    probe_cfg = deepcopy(cfg)
    probe_cfg.n_agents, probe_cfg.max_agents = 0, 1
    sim = Sim(probe_cfg)
    eco = sim.eco
    budget = eco.sunlight * np.asarray(getattr(eco, 'solar_factor', np.ones(eco.n_cells)))
    rates = producers.fixation_rate(eco, budget)
    water = sim.layers[0].terrain['water'].ravel() if sim.layers else np.zeros(eco.n_cells, dtype=bool)
    land = ~water
    neutral = _neutral_row()
    overhead = sim.cfg.base_metab if getattr(eco, 'physical_units', False) else 1.
    gene_cost = overhead * float(genetics.gene_cost(neutral[None, :])[0])
    demand = sim.cfg.base_metab * (0.7 + 0.6 * float(neutral[G_METAB]) / 255) + gene_cost
    route = max(sim._body_routes(sim.food_cid), key=lambda r: r['net']/r['n'])
    net = float(route['net'] / route['n'])  # includes actual engine heat and activation
    work = float(route['work'] / route['n'])
    birth = sim.body_profiles.mean(axis=0)
    replacement = birth * float(sim._body_turn_fractions(np.array([demand]), birth[None, :])[0])
    assembly = sim.body_k_syn * float(replacement @ sim.body_mass)
    total_demand = demand + assembly
    per_cell_energy = rates * net / total_demand
    reserve = birth[:cfg.n_elements] + 2 * sim.decide_period * replacement[:cfg.n_elements]
    required = reserve > 0
    per_cell_elements = (eco.stock[:, required] / reserve[required]).min(axis=1)
    energy_bound = float(per_cell_energy[land].sum())
    element_bound = float((eco.stock[land].sum(axis=0)[required] / reserve[required]).min())
    # Goods/organisms can move and trade. Sum stock by element before taking
    # its minimum; isolated-cell minima would impose nonexistent trade walls.
    predicted = int(np.floor(min(energy_bound, element_bound)))
    return dict(predicted=predicted, max_agents=max(1,4*predicted),
                prediction_kind='full_capture_resource_upper_bound',
                n_hab_cells=int(np.count_nonzero(land & (rates > 0))),
                sunlight=float(eco.sunlight), food_cid=int(sim.food_cid),
                food_exergy=net, food_net_energy=net, food_activation=work,
                food_molecules_per_tick=float(rates[land].sum()),
                food_energy_flux=float(rates[land].sum()*net),
                metab_cost=demand, gene_cost=gene_cost, assembly_cost=assembly,
                raw_flux_agents=energy_bound, element_supply_agents=element_bound,
                element_reserve_agents=float(per_cell_elements[land].sum()),
                per_agent_turnover=replacement[:cfg.n_elements].tolist(),
                accessible_element_stock=eco.stock[land].sum(axis=0).tolist(),
                external_element_flux=[0.]*cfg.n_elements if getattr(eco,'physical_units',False) else None,
                agent_step_work=total_demand, planet=planet_info_from_cfg(cfg))


def planet_info_from_cfg(cfg: WorldConfig) -> dict:
    """Planet summary for cfg's world (solvent, life element, mean T in K,
    zone-label shares). Built from the same terrain code the simulation
    uses, without creating agents. Returns {} when geography is off."""
    if not getattr(cfg, "geography", False):
        return {}
    from .terrain import generate_planet, planet_for
    # Same seed convention as GeographyLayer.on_init (cfg.seed + 1000), so
    # this summary describes the exact terrain the simulation builds.
    t = generate_planet(cfg.width, cfg.height, cfg.n_elements,
                        rng=cfg.seed + 1000)
    planet = planet_for(cfg.seed + 1000, cfg.width, cfg.height,
                        t["elevation"], t["water"], t["river"], t["coast"])
    if cfg.body_model == 'chnops_v1':
        from .planet_gen import generate
        from .world_geo import load_world_scale
        planet = generate(cfg.seed+1000, cfg.width, cfg.height, t['elevation'],
                          t['water'], t['river'], t['coast'], solvent_name=load_world_scale()['reservoir_solvent'])
    lab = np.asarray(planet['label']).ravel()
    shares = {name: float(np.mean(lab == i))
              for i, name in enumerate(planet["label_names"])}
    return {
        "summary": planet["summary"] if isinstance(planet.get("summary"), str)
        else str(planet.get("summary")),
        "solvent": planet["solvent"]["solvent"]["name"],
        "life_element": planet["life"]["element"],
        "mean_T_K": float(planet["mean_T_K"]),
        "Ea_kJ_per_mol": float(planet["Ea_kJ_per_mol"]),
        "params": dict(planet["params"]),
        "zone_shares": shares,
    }


def generate_world(seed: int, size: str = "medium", **overrides) -> WorldConfig:
    """Build the game world config for seed/size.

    n_agents = the declared founding cohort (FOUNDERS, capped by the physical capacity bound); the
    capacity itself is reported in cfg.capacity_info. Overrides set WorldConfig fields.
    """
    cfg = base_config(seed, size)
    for key in overrides:
        if not hasattr(cfg, key):
            raise ValueError("unknown WorldConfig field: %s" % key)
    n_agents_given = overrides.pop("n_agents", None)
    max_agents_given = overrides.pop("max_agents", None)
    for key, value in overrides.items():
        setattr(cfg, key, value)
    info = carrying_capacity(cfg)
    if int(info["predicted"]) < 1 and n_agents_given is None:
        raise ValueError("this planet cannot support even one organism of the founding species "
                         "(physical capacity bound %r); choose another seed" % info["predicted"])
    founders = min(FOUNDERS[size], int(info["predicted"]))
    cfg.n_agents = founders if n_agents_given is None else n_agents_given
    if max_agents_given is not None:
        cfg.max_agents = max_agents_given
    else:
        cfg.max_agents = max(MAX_AGENTS_PER_FOUNDER * int(cfg.n_agents), int(cfg.n_agents) + 1)
    info["founders"] = int(cfg.n_agents)
    try:
        cfg.planet_info = info.get("planet", {})
        cfg.capacity_info = {k: v for k, v in info.items() if k != "planet"}
    except AttributeError:
        pass
    return cfg
