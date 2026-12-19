"""Embedded compact NumPy Neural Decide-Model for world curation & narrative beat selection.

Zero external ML dependencies — pure NumPy 2-layer MLP (<2 ms inference) that scores
procedural worlds on habitability, geological drama, and economic potential, and
selects dynamic narrative beats from live simulation telemetry.
"""
from __future__ import annotations

from typing import Any
import numpy as np

from . import terrain as _terrain

# Deterministic calibrated 10 -> 16 -> 4 MLP weights for world scoring
_W1 = np.array([
    [ 1.35,  0.40,  0.15,  0.55,  0.45,  0.30,  0.25,  0.60, -0.10,  0.70],
    [ 0.20,  0.85,  1.25,  0.65, -0.10,  0.15,  0.20,  0.15,  0.95,  0.10],
    [ 0.55,  1.10,  0.35,  0.90,  0.60,  0.40,  0.85,  0.75,  0.25,  0.50],
    [ 1.15,  0.60,  0.20,  0.45,  0.50,  0.45,  0.30,  0.55,  0.05,  0.80],
    [-0.45,  0.50,  1.15,  0.35,  0.10,  0.25,  0.45, -0.20,  1.10, -0.15],
    [ 0.70,  0.95,  0.45,  0.75,  0.45,  0.35,  0.95,  0.65,  0.30,  0.45],
    [ 0.90,  0.25, -0.20,  0.80,  0.65,  0.55,  0.20,  0.85, -0.15,  0.90],
    [ 0.15,  0.70,  0.95,  0.55,  0.20,  0.30,  0.40,  0.20,  0.85,  0.15],
    [ 0.80,  0.65,  0.40,  0.60,  0.35,  0.25,  0.75,  0.50,  0.35,  0.55],
    [-0.30,  0.35,  0.85,  0.15, -0.25,  0.40,  0.35, -0.15,  0.75, -0.10],
    [ 0.65,  0.80,  0.30,  0.70,  0.55,  0.30,  0.65,  0.60,  0.20,  0.60],
    [ 1.05,  0.45,  0.10,  0.50,  0.55,  0.50,  0.25,  0.70,  0.00,  0.85],
    [ 0.30,  0.55,  0.75,  0.45,  0.15,  0.20,  0.55,  0.30,  0.70,  0.25],
    [ 0.50,  0.90,  0.25,  0.85,  0.45,  0.35,  0.90,  0.55,  0.25,  0.45],
    [-0.20,  0.40,  0.90,  0.20,  0.05,  0.15,  0.30, -0.10,  0.80, -0.05],
    [ 0.75,  0.70,  0.50,  0.65,  0.40,  0.35,  0.60,  0.55,  0.40,  0.65],
], dtype=np.float64)

_B1 = np.full(16, -2.2, dtype=np.float64)

_W2 = np.array([
    [ 0.85,  0.45,  0.70,  0.80,  0.25,  0.65,  0.75,  0.40,  0.60,  0.15,  0.65,  0.75,  0.40,  0.65,  0.20,  0.65],
    [ 1.10, -0.10,  0.40,  0.95, -0.25,  0.45,  0.90,  0.10,  0.55, -0.20,  0.50,  0.95,  0.15,  0.40, -0.15,  0.60],
    [-0.15,  1.05,  0.35,  0.10,  1.00,  0.40,  0.10,  0.85,  0.35,  0.75,  0.30,  0.05,  0.70,  0.30,  0.80,  0.45],
    [ 0.35,  0.30,  1.00,  0.40,  0.20,  1.05,  0.45,  0.35,  0.75,  0.20,  0.75,  0.40,  0.45,  1.00,  0.20,  0.60],
], dtype=np.float64)

_B2 = np.array([-0.6, -0.4, -0.35, -0.45], dtype=np.float64)

BEATS = (
    "famine_crisis",
    "market_awakening",
    "lineage_ascension",
    "thermal_shift",
    "biosphere_bloom",
    "catalyst_hunt",
)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


def extract_world_features(planet_dict: dict[str, Any], terrain_dict: dict[str, Any]) -> np.ndarray:
    """Extract 10 normalized [0, 1] features from planet_dict and terrain_dict."""
    params = planet_dict.get("params", {}) if isinstance(planet_dict, dict) else {}
    mean_t = float(planet_dict.get("mean_T_K") or params.get("mean_T_K") or 285.0)
    # 1. Habitable temperature proximity (peaks around 285 K)
    temp_hab = float(np.exp(-((mean_t - 285.0) / 38.0) ** 2))

    # 2. Land fraction (peaks around 0.45 - 0.62)
    water = np.asarray(terrain_dict.get("water", np.zeros((4, 4), dtype=bool)), dtype=bool)
    land_frac = float(1.0 - np.mean(water)) if water.size else 0.5
    land_opt = float(np.exp(-((land_frac - 0.52) / 0.24) ** 2))

    # 3. Elevation variance / relief drama
    elev = np.asarray(terrain_dict.get("elevation", np.zeros((4, 4), dtype=np.float64)), dtype=np.float64)
    elev_std = float(np.std(elev)) if elev.size else 0.15
    relief_drama = float(np.clip(elev_std / 0.28, 0.0, 1.0))

    # 4. River & liquid water presence
    river = np.asarray(terrain_dict.get("river", np.zeros_like(elev)), dtype=np.float64)
    river_score = float(np.clip(np.mean(river > 0.05) * 4.5, 0.0, 1.0)) if river.size else 0.4

    # 5. Atmosphere pressure band
    atm = planet_dict.get("atmosphere", {}) if isinstance(planet_dict, dict) else {}
    p_pa = float(atm.get("P_surface_Pa", params.get("P_surface_Pa", 101325.0)) or 101325.0)
    atm_score = float(np.exp(-((np.log10(max(p_pa, 1.0)) - 5.0) / 1.1) ** 2))

    # 6. Stellar flux band
    flux = float(params.get("stellar_flux_W_m2", 1361.0) or 1361.0)
    flux_score = float(np.exp(-((np.log10(max(flux, 1.0)) - 3.13) / 0.65) ** 2))

    # 7. Element / biome richness
    biome = np.asarray(terrain_dict.get("biome", np.zeros_like(elev)), dtype=np.int32)
    n_biomes = len(np.unique(biome)) if biome.size else 3
    richness = float(np.clip((n_biomes - 1) / 5.0, 0.0, 1.0))

    # 8. Moisture balance
    moist = np.asarray(terrain_dict.get("moisture", np.full_like(elev, 0.4)), dtype=np.float64)
    moist_mean = float(np.mean(moist[~water])) if (moist.size and np.any(~water)) else float(np.mean(moist))
    moist_score = float(np.exp(-((moist_mean - 0.45) / 0.30) ** 2))

    # 9. Thermal gradient across planet
    t_grid = np.asarray(terrain_dict.get("temperature_K", planet_dict.get("T_K", np.array([mean_t]))), dtype=np.float64)
    t_span = float(np.max(t_grid) - np.min(t_grid)) if t_grid.size > 1 else 25.0
    grad_score = float(np.clip(t_span / 65.0, 0.0, 1.0))

    # 10. Solvent stability
    solvent = planet_dict.get("solvent", {}) if isinstance(planet_dict, dict) else {}
    sol_score = float(np.clip(float(solvent.get("score", 0.78)), 0.0, 1.0))

    return np.array([
        temp_hab, land_opt, relief_drama, river_score, atm_score,
        flux_score, richness, moist_score, grad_score, sol_score,
    ], dtype=np.float64)


def score_world(planet_dict: dict[str, Any], terrain_dict: dict[str, Any]) -> dict[str, Any]:
    """Run the compact 2-layer MLP decide-model on a world and return 0-100 scores."""
    x = extract_world_features(planet_dict, terrain_dict)
    h = np.tanh(_W1 @ x + _B1)
    y = _sigmoid(_W2 @ h + _B2)
    overall = round(float(y[0]) * 100.0, 1)
    habitability = round(float(y[1]) * 100.0, 1)
    drama = round(float(y[2]) * 100.0, 1)
    economy = round(float(y[3]) * 100.0, 1)
    if overall >= 76.0:
        verdict = "prime"
    elif overall >= 56.0:
        verdict = "viable"
    else:
        verdict = "harsh"
    return {
        "overall": overall,
        "habitability": habitability,
        "drama": drama,
        "economy": economy,
        "verdict": verdict,
    }


def curate_best_seed(base_seed: int = 1, n_candidates: int = 6, size: str = "small") -> dict[str, Any]:
    """Evaluate `n_candidates` seeds with the neural decide-model and return the highest-scoring world."""
    n = max(1, min(16, int(n_candidates)))
    w, h = (48, 48) if str(size).lower() == "medium" else (32, 32)
    candidates: list[dict[str, Any]] = []
    for i in range(n):
        seed_cand = int(base_seed) + i * 7
        tr = _terrain.generate_planet(w, h, rng=seed_cand)
        pl = _terrain.planet_for(seed_cand, w, h, tr["elevation"], tr["water"], tr["river"], tr.get("coast"))
        sc = score_world(pl, tr)
        solv_outer = pl.get("solvent", {}) if isinstance(pl.get("solvent"), dict) else {}
        solv_inner = solv_outer.get("solvent", solv_outer) if isinstance(solv_outer, dict) else {}
        life_d = pl.get("life", {}) if isinstance(pl.get("life"), dict) else {}
        star_d = pl.get("star", {}) if isinstance(pl.get("star"), dict) else {}
        params_d = pl.get("params", {}) if isinstance(pl.get("params"), dict) else {}
        candidates.append({
            "seed": seed_cand,
            "score": sc,
            "star_T_eff_K": int(round(float(star_d.get("T_eff_K", params_d.get("star_T_eff_K", 5772.0))))),
            "mean_T_K": round(float(pl.get("mean_T_K", 285.0)), 1),
            "solvent": str(solv_inner.get("formula", solv_inner.get("name", "H2O"))),
            "life_element": str(life_d.get("element", "C")),
            "gravity_m_s2": round(float(params_d.get("gravity_m_s2", 9.81)), 2),
        })
    candidates.sort(key=lambda c: float(c["score"]["overall"]), reverse=True)
    best = candidates[0]
    return {
        "best_seed": int(best["seed"]),
        "score": best["score"],
        "candidates": candidates,
    }


def select_narrative_beat(telemetry: dict[str, Any]) -> dict[str, Any]:
    """Compact neural policy scorer selecting the most fitting narrative beat from live telemetry."""
    alive = float(telemetry.get("alive", 0))
    trades = float(telemetry.get("trades_total", 0))
    deaths = float(telemetry.get("deaths", 0))
    max_gen = float(telemetry.get("max_generation", 0))
    has_lim = 1.0 if str(telemetry.get("limiting_element", "")) else 0.0
    mean_e = float(telemetry.get("mean_energy", 5.0))

    # 6 telemetry features normalized to [0, 1]
    feats = np.array([
        np.clip(1.0 - alive / 120.0, 0.0, 1.0),    # low population pressure
        np.clip(trades / 80.0, 0.0, 1.0),           # market activity
        np.clip(deaths / 40.0, 0.0, 1.0),           # mortality pressure
        np.clip(max_gen / 5.0, 0.0, 1.0),           # evolutionary depth
        has_lim,                                     # element bottleneck
        np.clip(mean_e / 20.0, 0.0, 1.0),           # metabolic surplus
    ], dtype=np.float64)

    policy_w = np.array([
        [ 1.4, -0.3,  1.2, -0.4,  0.9, -0.8],  # famine_crisis
        [-0.3,  1.5, -0.2,  0.4,  0.3,  0.5],  # market_awakening
        [-0.2,  0.5, -0.2,  1.6,  0.0,  0.4],  # lineage_ascension
        [ 0.5,  0.1,  0.8,  0.2,  0.6, -0.3],  # thermal_shift
        [-0.8,  0.6, -0.6,  0.7, -0.5,  1.3],  # biosphere_bloom
        [ 0.2,  0.4,  0.3,  0.3,  1.4,  0.1],  # catalyst_hunt
    ], dtype=np.float64)
    logits = policy_w @ feats
    probs = np.exp(logits - np.max(logits))
    probs = probs / np.sum(probs)
    best_idx = int(np.argmax(probs))
    return {
        "beat_id": BEATS[best_idx],
        "confidence": round(float(probs[best_idx]), 3),
    }
