"""Seeded world generator: world config + carrying-capacity agent count.

Default physics (the game): decider="energy", chem_elements="real",
chem_canonical="fast", n_elements=9, geography=True.

Agent count follows from the energy flux the ecology can deliver as food
and the metabolic cost of an average agent (owner's rule: one consistent
physical system, no tuned headcount)::

    per-cell plant growth cap (molecules/tick, zero toxic load):
        g = 0.32 * sunlight / exergy            # ecology.py: _biology
    world food-molecule flux:
        F = n_hab * g
    usable food-energy flux (assimilation):
        E = F * exergy * assim_eff              # exergy cancels out
    per-agent maintenance cost (gene-neutral):
        C = base_metab * (0.7 + 0.6 * g_metab) + gene_cost(neutral)
    raw headcount  N_raw = E / C
    predicted      N = round(ETA_CAPTURE * N_raw)

ETA_CAPTURE = 0.18 is not hand-picked: it is the mean measured capture
efficiency (alive at t=500 / N_raw) over seeds 1-5 on the 48x48 geography
configuration, starting each run at 1500 agents (calibration 2026-10-30:
etas 0.1927, 0.1682, 0.1831, 0.1846, 0.1722). It absorbs everything the
flux upper bound ignores: grazer interception (Lotka-Volterra 0.6
conversion / 0.025 mortality), toxic-load derating 1/(1+0.025*load),
foraging shortfall (15-way action choice with Gumbel noise, decide every
4th tick), movement, spoilage, reproduction overhead. Validation (start at
N, alive at t=1000) is reported in reports/p8h_A1_worldgen.md.
Re-measured 2026-10-30 under continuous-zone physics (productivity =
insolation x liquid-availability x Arrhenius kinetics, normalised): raw
headcount N_raw is unchanged in form (n_hab x 0.32 x sunlight x assim / C)
and N-start runs give alive/N_raw = 0.15-0.19 at t=500-1500 (raw Sim) and
0.13-0.15 at t=800 in interactive play with a harvesting player; see
reports/p8h_W_planet.md. ETA_CAPTURE = 0.18 is retained: it predicts the
unharvested carrying capacity, and starting there the population is
viable (births ~= deaths, never extinct, never capped).
A first-principles derivation would replace ETA_CAPTURE by the product of
the named loss factors (0.6 grazer conversion, 1/(1+0.025*load) toxicity,
foraging interception probability, decision duty cycle); ETA_CAPTURE is
their measured joint value.
"""

from __future__ import annotations

import numpy as np

from .contracts import G_ASSIM, WorldConfig

SIZES: dict[str, tuple[int, int]] = {
    "small": (32, 32),
    "medium": (48, 48),
    "large": (64, 64),
}

NEUTRAL_BYTE = 128  # gene-neutral genome byte; trait ~= range midpoint

# Mean measured capture efficiency, seeds 1-5, medium geography world
# (alive@t500 from 1500-start runs divided by the raw flux headcount).
ETA_CAPTURE = 0.18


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
        geography=True, n_agents=0, max_agents=1,
    )


def carrying_capacity(cfg: WorldConfig) -> dict:
    """Predict agents for cfg's world; returns predicted count and factors.

    Builds a throw-away Sim (n_agents=0) so habitability, food exergy and
    sunlight are read from the same code paths the simulation uses. The
    probe build is deterministic for a given cfg.
    """
    from . import genetics
    from .sim import Sim

    probe_cfg = WorldConfig(
        seed=cfg.seed, width=cfg.width, height=cfg.height,
        n_elements=cfg.n_elements, decider=cfg.decider,
        chem_elements=cfg.chem_elements, chem_canonical=cfg.chem_canonical,
        chem_barrier=cfg.chem_barrier, geography=cfg.geography,
        modifiers=cfg.modifiers, matter_effects=cfg.matter_effects,
        info_channels=cfg.info_channels, sexes=cfg.sexes,
        discovery_metrics=cfg.discovery_metrics, physics=cfg.physics,
        pool=cfg.pool, soil=cfg.soil, planet=cfg.planet, tribes=cfg.tribes,
        n_agents=0, max_agents=1, ticks_per_day=cfg.ticks_per_day,
        base_metab=cfg.base_metab,
    )
    sim = Sim(probe_cfg)
    sunlight = float(sim.eco.sunlight)  # thermobox/ecology.py:132
    food_cid = int(sim.food_cid)  # selected thermobox/sim.py:337-342
    exergy = float(sim.chem.exergy_value(food_cid))  # thermobox/chem.py:326
    if not np.isfinite(exergy) or exergy <= 0:
        raise ValueError("food has no positive exergy for seed %d" % cfg.seed)
    cap_food = np.asarray(
        sim.eco.cap[:, sim.eco.food_element], dtype=np.float64)
    # world_geo.py sets ocean caps from the solvent reservoir (not zero), so
    # only land cells count toward the accessible food flux.
    layers = getattr(sim, "layers", [])
    water = layers[0].terrain["water"].ravel() if layers else None
    land = ~water if water is not None else np.ones_like(cap_food, dtype=bool)
    n_hab = int(((cap_food > 0) & land).sum())
    neutral = _neutral_row()
    assim_eff = min(0.95, 0.8 * float(genetics.trait(neutral, G_ASSIM)))
    # thermobox/sim.py:1272 (consume) and :1861-1866 (metabolism tick).
    metab_gene = NEUTRAL_BYTE / 255.0
    gene_cost = float(genetics.gene_cost(neutral.reshape(1, -1))[0])
    metab_cost = float(cfg.base_metab) * (0.7 + 0.6 * metab_gene) + gene_cost
    # thermobox/ecology.py:385 caps per-cell growth at
    # 0.32 * sunlight / exergy / (1 + 0.025 * load); load = 0 here.
    food_energy_flux = n_hab * 0.32 * sunlight * assim_eff
    raw = food_energy_flux / metab_cost
    predicted = max(1, int(round(ETA_CAPTURE * raw)))
    planet = planet_info_from_cfg(cfg)
    return {
        "predicted": predicted,
        "max_agents": 4 * predicted,
        "n_hab_cells": n_hab,
        "sunlight": sunlight,
        "food_cid": food_cid,
        "food_exergy": exergy,
        "assim_eff": assim_eff,
        "metab_cost": metab_cost,
        "gene_cost": gene_cost,
        "food_energy_flux": food_energy_flux,
        "raw_flux_agents": raw,
        "eta_capture": ETA_CAPTURE,
        "planet": planet,
    }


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
    lab = np.asarray(t["zone_label"]).ravel()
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
    """Build the game world config for seed/size with a capacity agent count.

    Overrides set WorldConfig fields (e.g. geography=False). Unless
    n_agents/max_agents are overridden, n_agents is the predicted carrying
    capacity and max_agents is 4x predicted so the population never caps.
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
    cfg.n_agents = info["predicted"] if n_agents_given is None else n_agents_given
    if max_agents_given is not None:
        cfg.max_agents = max_agents_given
    else:
        cfg.max_agents = max(4 * int(cfg.n_agents), int(cfg.n_agents) + 1)
    try:
        cfg.planet_info = info.get("planet", {})
    except AttributeError:
        pass
    return cfg
