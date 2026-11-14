"""W25: planet facts for the reference world (seed 1, small), from worldgen.planet_info_from_cfg."""
import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)
from thermobox.worldgen import generate_world, planet_info_from_cfg
from thermobox.presets import preset_args

_p = preset_args("reference")
_flags = _p.get("flags", [])
cfg = generate_world(seed=_p["seed"], size=_p["size"])
info = planet_info_from_cfg(cfg)
out = {
    "summary": info["summary"],
    "solvent": info["solvent"],
    "life_element": info["life_element"],
    "mean_T_K": round(info["mean_T_K"], 1),
    "Ea_kJ_per_mol": round(info["Ea_kJ_per_mol"], 1),
    "zone_shares": {k: round(v, 4) for k, v in info["zone_shares"].items()},
    "params": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in info["params"].items()},
    "grid": [cfg.width, cfg.height],
    "max_agents": cfg.max_agents,
    "n_agents": cfg.n_agents,
    "flags": sorted(k for k in vars(cfg) if getattr(cfg, k) is True),
}
print(json.dumps(out, indent=1, default=str))
