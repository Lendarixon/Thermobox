"""Deterministic Godot 4 bridge, derived SI / reverse-TRPG stats, and chunk reconstruction.

Follows ENGINE_HANDOFF §8 & §13:
- Authoritative world state lives strictly inside Thermobox `Sim`.
- Derived UI / RPG stats (`x/128 # y` and physical SI readouts) never write back
  into physics or override conservation rules.
- Local JRPG scene chunks use pure `f(world_seed, chem_hash, cx, cy, cell_snapshot) + delta_journal`
  with explicit 64-bit SplitMix64 seeding so chunk visit order never changes terrain or props.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from .body import body_status
from .contracts import (
    A_ACCEPT, A_CONSUME, A_EXPLORE, A_HARVEST, A_IDLE, A_IMITATE, A_INVEST,
    A_MATE, A_MOVE, A_OFFER, A_REACT, A_REST, A_SEIZE, A_STORE, A_TELL,
    G_AGGR, G_ASSIM, G_CARRY, G_FECUND, G_LEARN, G_LONGEV, G_MEMCAP, G_METAB,
    G_PERCEPT, G_RISK, G_SOCIAL, G_SPEED, G_STRENGTH, G_TIMEPREF, G_TOXRES,
    G_TRUST, INV_SLOTS, N_ACTIONS, PROP_DIM, PROP_NAMES,
    P_DENSITY, P_ENERGY_YIELD, P_HARDNESS, P_NUTRITION, P_POWER,
    P_STABILITY, P_THRESHOLD, P_TOXICITY, Reaction, WorldConfig,
)
from . import genetics
from . import inventory as inv
from . import matter_effects
from . import materials
from . import mechanisms
from . import optics
from . import neural_curator
from .ai_director import AIDirector
from . import planet_gen
from .sim import Sim
from .terrain import BIOME_NAMES, ZONE_NAMES
from .world_geo import load_world_scale, parcel_moles
from ui.goals import LifeTracker, lineage_score


_MASK64 = 0xFFFFFFFFFFFFFFFF
_TRPG_SCALE = 128

ACTION_NAME_BY_ID: dict[int, str] = {
    A_IDLE: "idle",
    A_MOVE: "move",
    A_HARVEST: "harvest",
    A_REACT: "react",
    A_OFFER: "offer",
    A_ACCEPT: "accept",
    A_STORE: "store",
    A_CONSUME: "consume",
    A_INVEST: "invest",
    A_EXPLORE: "explore",
    A_SEIZE: "seize",
    A_IMITATE: "imitate",
    A_REST: "rest",
    A_MATE: "mate",
    A_TELL: "tell",
}
ACTION_ID_BY_NAME: dict[str, int] = {name: aid for aid, name in ACTION_NAME_BY_ID.items()}

_TRPG_GENE_AXES: tuple[tuple[str, int, str], ...] = (
    ("STR", G_STRENGTH, "strength"),
    ("END", G_TOXRES, "toxin_res"),
    ("DEX", G_SPEED, "speed"),
    ("INT", G_LEARN, "learn_rate"),
    ("PER", G_PERCEPT, "perception"),
    ("WIS", G_TIMEPREF, "time_pref"),
    ("CHA", G_SOCIAL, "sociability"),
    ("TRU", G_TRUST, "trust"),
    ("AGG", G_AGGR, "aggression"),
    ("RSK", G_RISK, "risk"),
    ("MET", G_METAB, "metab_rate"),
    ("ASM", G_ASSIM, "assimilation"),
    ("MEM", G_MEMCAP, "memory_cap"),
    ("FEC", G_FECUND, "fecundity"),
    ("CAR", G_CARRY, "carry_cap"),
    ("LON", G_LONGEV, "longevity"),
)


def splitmix64(x: int) -> int:
    """Stateless 64-bit SplitMix64 mixing step."""
    z = (int(x) + 0x9E3779B97F4A7C15) & _MASK64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK64
    return (z ^ (z >> 31)) & _MASK64


def mix_seed(*parts: int | str) -> int:
    """Deterministically mix integer/string components into a 64-bit seed."""
    state = 0x243F6A8885A308D3
    for part in parts:
        if isinstance(part, str):
            val = int.from_bytes(hashlib.blake2b(part.encode("utf-8"), digest_size=8).digest(), "little")
        else:
            val = int(part) & _MASK64
        state = splitmix64(state ^ val)
    return state


def _unit_float(seed: int, stream: int) -> float:
    """Return a deterministic float in [0, 1) from (seed, stream) without global RNG."""
    bits = splitmix64(seed ^ splitmix64(stream)) >> 11
    return bits / float(1 << 53)


def _json_scalar(value: Any) -> Any:
    """Convert numpy scalars/arrays into strict RFC-JSON-serializable built-ins."""
    if isinstance(value, np.ndarray):
        return _json_scalar(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        f = float(value)
        return f if math.isfinite(f) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, dict):
        return {str(k): _json_scalar(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_scalar(v) for v in value]
    return value


def _element_symbols(sim: Sim) -> list[str]:
    """Return element symbols of length `sim.cfg.n_elements`, generating E0..En if unset."""
    n = int(getattr(sim.cfg, "n_elements", 0))
    raw = getattr(sim.chem, "element_symbols", None)
    if raw:
        return [str(s) for s in list(raw)[:n]]
    return [f"E{i}" for i in range(n)]


def compound_formula(sim: Sim, cid: int) -> str:
    """Return Hill-system empirical formula (e.g. 'C2H6O') for compound `cid`."""
    c = int(cid)
    if c < 0 or c >= int(getattr(sim.chem, "n_compounds", 0)):
        return f"cid:{c}"
    elems, _ = sim.chem.graph(c)
    syms = _element_symbols(sim)
    counts = np.bincount(np.asarray(elems, dtype=np.int64), minlength=len(syms))
    parts: list[str] = []
    used: set[str] = set()
    has_c = "C" in syms and counts[syms.index("C")] > 0
    for sym in (("C", "H") if has_c else ()):
        if sym in syms:
            cnt = int(counts[syms.index(sym)])
            if cnt > 0:
                parts.append(f"{sym}{cnt if cnt > 1 else ''}")
                used.add(sym)
    for sym in sorted(s for s in syms if s not in used):
        cnt = int(counts[syms.index(sym)])
        if cnt > 0:
            parts.append(f"{sym}{cnt if cnt > 1 else ''}")
    return "".join(parts) or f"cid:{c}"


def chem_fingerprint(sim: Sim) -> str:
    """Short stable hex digest of active chemistry table."""
    syms = ",".join(_element_symbols(sim))
    n_c = int(getattr(sim.chem, "n_compounds", 0))
    payload = f"{syms}|{n_c}|{int(getattr(sim.cfg, 'n_elements', 0))}"
    return hashlib.blake2b(payload.encode("utf-8"), digest_size=8).hexdigest()


def _find_matter_layer(sim: Sim):
    for layer in getattr(sim, "layers", ()):
        if hasattr(layer, "cm_cid") and hasattr(layer, "cm_qty"):
            return layer
    return None


class _BridgeSim(Sim):
    """Module-level `Sim` subclass accounting `MatterLayer` & bridge deltas in closed ledger."""

    @property
    def matter(self):
        return _find_matter_layer(self)

    def _mass_total(self):
        total = float(super()._mass_total())
        escrow = getattr(self, "_bridge_journal_escrow", None)
        if escrow:
            for cid, qty in escrow.items():
                if qty != 0.0:
                    total += float(qty) * float(self.chem.mass(int(cid)))
        c_atoms = getattr(self, "_bridge_creative_atoms", None)
        if c_atoms is not None:
            n_e = int(self.cfg.n_elements)
            total -= float(np.asarray(c_atoms, dtype=np.float64)[:n_e] @ self.chem.elem_mass[:n_e])
        return float(total)

    def _element_total(self):
        total = np.array(super()._element_total(), dtype=np.float64)
        self.eco._ensure_atom_counts()
        counts = self.eco._atom_counts
        n_e = len(total)
        ml = _find_matter_layer(self)
        if ml is not None:
            cids = np.asarray(ml.cm_cid)
            qtys = np.asarray(ml.cm_qty, dtype=np.float64)
            valid = (cids >= 0) & (cids < len(counts)) & (qtys > 0.0)
            if np.any(valid):
                amounts = np.bincount(cids[valid], weights=qtys[valid], minlength=len(counts))
                total += (amounts @ counts)[:n_e]
        escrow = getattr(self, "_bridge_journal_escrow", None)
        if escrow:
            for cid, qty in escrow.items():
                if qty != 0.0:
                    total += float(qty) * counts[int(cid)][:n_e]
        c_atoms = getattr(self, "_bridge_creative_atoms", None)
        if c_atoms is not None:
            total -= np.asarray(c_atoms, dtype=np.float64)[:n_e]
        return total

    def _formation_H_total(self):
        total = float(super()._formation_H_total())
        H = self._formation_array()
        ml = _find_matter_layer(self)
        if ml is not None:
            cids = np.asarray(ml.cm_cid)
            qtys = np.asarray(ml.cm_qty, dtype=np.float64)
            valid = (cids >= 0) & (cids < len(H)) & (qtys > 0.0)
            if np.any(valid):
                total += float((H[cids[valid]] * qtys[valid]).sum(dtype=np.float64))
        escrow = getattr(self, "_bridge_journal_escrow", None)
        if escrow:
            for cid, qty in escrow.items():
                if qty != 0.0:
                    total += float(qty) * float(self.chem.formation_energy(int(cid)))
        total -= float(getattr(self, "_bridge_creative_H", 0.0))
        total -= float(getattr(self, "_bridge_mineral_H", 0.0))
        return float(total)


def _ensure_bridge_sim(sim: Sim) -> _BridgeSim:
    """Upgrade `sim` to `_BridgeSim` in-place when bridge conservation accounting is active."""
    if not isinstance(sim, _BridgeSim):
        sim.__class__ = _BridgeSim
    return sim  # type: ignore[return-value]


def _parse_flags(flags: str | tuple[str, ...] | list[str] | None) -> list[str]:
    if flags is None:
        return []
    if isinstance(flags, str):
        return [tok.strip().lower() for tok in flags.split(",") if tok.strip() and tok.strip().lower() != "none"]
    return [str(tok).strip().lower() for tok in flags if str(tok).strip() and str(tok).strip().lower() != "none"]


def _compact_mechanisms_patch(data: dict[str, Any]) -> dict[str, Any]:
    """Columnar render view of a mechanisms patch (same individuals, same numbers).

    Only what the client draws: position, Greenhill height, stem/crown radius,
    branching and the producer colour (palette-indexed). Minerals are omitted:
    the client takes the ground colour from overworld `terrain.mineral_rgb`, the
    same mass-weighted optical colour of the cell stock. Full records (with
    `why`, composition, moduli) stay available without `compact`.
    """
    prods = data.get("producers", []) or []
    palette: list[list[float]] = []
    pal_idx: dict[tuple, int] = {}
    cols: dict[str, list] = {"x_m": [], "z_m": [], "h": [], "stem_r": [], "crown_r": [], "br": [], "ci": []}
    for r in prods:
        key = tuple(round(float(c), 4) for c in r.get("color_rgb", (0.5, 0.5, 0.5)))
        if key not in pal_idx:
            pal_idx[key] = len(palette)
            palette.append(list(key))
        cols["x_m"].append(round(float(r["x_m"]), 2))
        cols["z_m"].append(round(float(r["z_m"]), 2))
        cols["h"].append(round(float(r["height_m"]), 4))
        cols["stem_r"].append(round(float(r["stem_radius_m"]), 5))
        cols["crown_r"].append(round(float(r["crown_radius_m"]), 4))
        cols["br"].append(int(r.get("branching", 0)))
        cols["ci"].append(pal_idx[key])
    out = {k: data[k] for k in ("schema", "x0_m", "z0_m", "size_m") if k in data}
    out["compact"] = True
    out["producer_cols"] = cols
    out["palette"] = palette
    if data.get("ground_cover"):
        out["ground_cover"] = data["ground_cover"]
    return out


def _attach_world_flags(sim: Sim, flag_tokens: list[str]) -> None:
    """Attach requested feature layers cleanly without breaking `Sim.save()` pickling."""
    from .world_matter import MatterLayer
    from .world_mod import ModifiersLayer
    from .world_social import SocialLayer

    want_mod = "modifiers" in flag_tokens
    want_matter = ("matter_effects" in flag_tokens) or ("matter" in flag_tokens)
    want_sexes = "sexes" in flag_tokens
    if not hasattr(sim, "layers") or sim.layers is None:
        sim.layers = []
    has_mod = any(type(layer).__name__ == "ModifiersLayer" for layer in sim.layers)
    has_matter = _find_matter_layer(sim) is not None
    has_sexes = any(type(layer).__name__ == "SocialLayer" for layer in sim.layers)

    if want_mod and not has_mod:
        sim.layers.append(ModifiersLayer(sim))
    if want_matter and not has_matter:
        # Mark pre-hooked so MatterLayer doesn't wrap `sim.step` in an unpicklable closure;
        # `Sim.step()` already invokes `layer.after_step()` for every registered layer.
        sim._matter_hooked = True
        sim.layers.append(MatterLayer(sim))
    if want_sexes:
        sim.sexes_enabled = True
        if not has_sexes:
            soc = SocialLayer(sim)
            soc.on_init()
            sim.layers.append(soc)
    if want_matter or _find_matter_layer(sim) is not None:
        _ensure_bridge_sim(sim)
    if "diurnal" in flag_tokens:
        sim.diurnal_cycle = True
        for layer in sim.layers:
            if hasattr(layer, "update_diurnal_insolation"):
                layer.update_diurnal_insolation(int(getattr(sim, "tick", 0)))
    if "climate" in flag_tokens:
        sim.cfg.climate = True
        if getattr(sim, "climate_state", None) is None:
            sim._init_climate()
    if "blocks" in flag_tokens:
        sim.cfg.blocks = True
        if getattr(sim, "matter_state", None) is None or getattr(sim, "block_vm", None) is None:
            sim._init_blocks()


def _compound_roles(props: np.ndarray) -> tuple[dict[str, float], str]:
    """Compute role capability multipliers via `matter_effects` + physical harvest score."""
    p_mat = np.asarray(props, dtype=np.float32).reshape(1, PROP_DIM)
    one = np.array([1.0], dtype=np.float32)
    move_eff = matter_effects.effect(p_mat, one, "move")
    store_eff = matter_effects.effect(p_mat, one, "store")
    defend_eff = matter_effects.effect(p_mat, one, "defend")
    react_eff = matter_effects.effect(p_mat, one, "react")
    harvest_eff = matter_effects.effect(p_mat, one, "harvest")

    stab = float(np.clip(props[P_STABILITY], 0.0, 1.0))
    pwr = float(np.clip(props[P_POWER], 0.0, 1.0))
    dens = float(np.tanh(max(0.0, float(props[P_DENSITY]))))
    harvest_phys = 0.2 + 2.0 * (0.4 * stab + 0.35 * pwr + 0.25 * dens)
    harvest_val = float(np.clip(
        0.5 * float(harvest_eff["harvest_yield"]) + 0.5 * harvest_phys,
        matter_effects.MIN_MULTIPLIER,
        matter_effects.MAX_MULTIPLIER,
    ))
    roles = {
        "move": float(move_eff["speed"]),
        "store": float(store_eff["preservation"]),
        "defend": float(defend_eff["defense"]),
        "react": float(react_eff["reaction_rate"]),
        "harvest": harvest_val,
    }
    # Compare relative excess above each role's natural Action baseline
    baselines = {
        "move": 1.38,
        "store": 1.18,
        "defend": 1.92,
        "react": 2.30,
        "harvest": 1.24,
    }
    dominant = max(
        roles.items(),
        key=lambda kv: ((kv[1] - baselines[kv[0]]) / baselines[kv[0]], kv[0]),
    )[0]
    return roles, dominant


def compound_summary(sim: Sim, cid: int) -> dict[str, Any]:
    """Export physical & role metadata for compound `cid` purely from `Sim.chem`, `materials`, `optics`, & `matter_effects`."""
    c = int(cid)
    syms = _element_symbols(sim)
    atoms_arr, _ = sim.chem.graph(c)
    atoms_tuple = tuple(int(e) for e in atoms_arr)
    counts = np.bincount(np.asarray(atoms_tuple, dtype=np.int64), minlength=len(syms))
    atoms_dict = {syms[e]: int(counts[e]) for e in range(len(syms)) if int(counts[e]) > 0}
    raw_props = np.asarray(sim.chem.properties(c), dtype=np.float32)
    props_dict = {str(name): float(raw_props[idx]) for idx, name in enumerate(PROP_NAMES)}
    formula = compound_formula(sim, c)
    roles, dominant = _compound_roles(raw_props)
    mat = materials.material_properties(sim.chem, c)
    rgb = optics.compound_rgb(c, chem=sim.chem)
    return {
        "cid": c,
        "formula": formula,
        "atoms": atoms_dict,
        "props": props_dict,
        "color": rgb,
        "rgb": rgb,
        "molar_mass_g_per_mol": mat["molar_mass_g_per_mol"],
        "mass_kg_per_mol": mat["mass_kg_per_mol"],
        "density_kg_m3": mat["density_kg_m3"],
        "youngs_modulus_Pa": mat["youngs_modulus_Pa"],
        "melt_K": mat["melt_K"],
        "boil_K": mat["boil_K"],
        "heat_capacity_J_mol_K": mat["heat_capacity_J_mol_K"],
        "heat_capacity_J_kg_K": mat["heat_capacity_J_kg_K"],
        "thermal_conductivity_W_m_K": mat["thermal_conductivity_W_m_K"],
        "band_gap_eV": mat["band_gap_eV"],
        "roles": roles,
        "dominant_role": dominant,
    }


def _reaction_delta_H(sim: Sim, rxn: Reaction) -> float:
    return float(
        sum(float(sim.chem.formation_energy(int(c))) * int(q) for c, q in rxn.produces.items())
        - sum(float(sim.chem.formation_energy(int(c))) * int(q) for c, q in rxn.consumes.items())
    )


def _reaction_threshold_K(sim: Sim, rxn: Reaction, catalyst: int | None = None) -> float:
    """Derive activation temperature (K) from barrier, enthalpy, catalysts, and `P_THRESHOLD`."""
    n_tot = 0
    thresh_sum = 0.0
    for c, q in rxn.consumes.items():
        if int(q) > 0:
            p = np.asarray(sim.chem.properties(int(c)), dtype=np.float64)
            thresh_sum += float(p[P_THRESHOLD]) * int(q)
            n_tot += int(q)
    mean_thresh = thresh_sum / max(1, n_tot)
    dH = _reaction_delta_H(sim, rxn)
    barrier = max(0.0, float(rxn.barrier))
    has_cat = bool(getattr(rxn, "catalysts", ())) and (
        catalyst is None or catalyst in rxn.catalysts or len(rxn.catalysts) > 0
    )
    cat_factor = 0.75 if (catalyst is not None and catalyst in getattr(rxn, "catalysts", ())) else (0.88 if has_cat else 1.0)
    excess = 140.0 * mean_thresh + 3.5 * min(barrier, 60.0) + 0.1 * max(0.0, dH)
    return float(round(260.0 + cat_factor * excess, 2))


def _reaction_formula_eq(sim: Sim, rxn: Reaction) -> str:
    def _side(side: dict[int, int]) -> str:
        parts = []
        for c, q in side.items():
            qi = int(q)
            if qi <= 0:
                continue
            f = compound_formula(sim, int(c))
            parts.append(f if qi == 1 else f"{qi} {f}")
        return " + ".join(parts)

    return f"{_side(rxn.consumes)} -> {_side(rxn.produces)}"


def reaction_summary(sim: Sim, rid: int, rxn: Reaction) -> dict[str, Any]:
    """Export reaction entry for catalog RPC."""
    return {
        "rid": int(rid),
        "consumes": {str(int(c)): int(q) for c, q in rxn.consumes.items() if int(q) > 0},
        "produces": {str(int(c)): int(q) for c, q in rxn.produces.items() if int(q) > 0},
        "delta_H": float(_reaction_delta_H(sim, rxn)),
        "threshold_K": float(_reaction_threshold_K(sim, rxn)),
        "formula_eq": _reaction_formula_eq(sim, rxn),
    }


def compounds_catalog(sim: Sim) -> dict[str, Any]:
    """Export full `Sim.chem` catalog (`compounds`, `reactions`, `element_symbols`)."""
    n_c = int(getattr(sim.chem, "n_compounds", 0))
    return {
        "compounds": [compound_summary(sim, c) for c in range(n_c)],
        "reactions": [reaction_summary(sim, rid, r) for rid, r in enumerate(getattr(sim, "reactions", ()))],
        "element_symbols": _element_symbols(sim),
    }


def normalize_action(action_dict: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize an incoming player action dictionary (name or id)."""
    if not isinstance(action_dict, dict):
        raise ValueError("action must be a JSON object")
    out = dict(action_dict)
    raw_act = out.get("act", A_REST)
    if isinstance(raw_act, str):
        key = raw_act.strip().lower()
        if key not in ACTION_ID_BY_NAME:
            raise ValueError(f"unknown action name: {raw_act!r}")
        act = ACTION_ID_BY_NAME[key]
    elif isinstance(raw_act, (int, np.integer)):
        act = int(raw_act)
    else:
        raise ValueError(f"invalid action type: {type(raw_act).__name__}")
    if not 0 <= act < N_ACTIONS:
        raise ValueError(f"action out of range: {act}")
    out["act"] = act
    if "dir" in out:
        d = out["dir"]
        if not isinstance(d, (list, tuple)) or len(d) != 2:
            raise ValueError("dir must be a 2-element sequence [dx, dy]")
        out["dir"] = (int(d[0]), int(d[1]))
    elif act == A_MOVE and ("dx" in out or "dy" in out):
        out["dir"] = (int(out.pop("dx", 0)), int(out.pop("dy", 0)))
    for int_key in ("cid", "give_cid", "want_cid", "target_id", "recipe", "reaction"):
        if int_key in out and out[int_key] is not None:
            out[int_key] = int(out[int_key])
    if "target" in out and isinstance(out["target"], (list, tuple)) and len(out["target"]) == 2:
        out["target"] = (str(out["target"][0]), int(out["target"][1]))
    for float_key in ("qty", "give_qty", "want_qty"):
        if float_key in out and out[float_key] is not None:
            val = float(out[float_key])
            if not np.isfinite(val) or val < 0:
                raise ValueError(f"{float_key} must be finite and non-negative")
            out[float_key] = val
    return out


def _trpg_entry(score_01: float, raw_value: float, label: str, unit: str = "") -> dict[str, Any]:
    """Build a reverse-TRPG `x/128 # y` stat entry derived from physical state."""
    clamped = float(np.clip(score_01, 0.0, 1.0))
    x = int(round(clamped * _TRPG_SCALE))
    raw = float(raw_value)
    suffix = f" {unit}" if unit else ""
    return {
        "score": x,
        "scale": _TRPG_SCALE,
        "raw": raw,
        "unit": unit,
        "label": label,
        "text": f"{x}/{_TRPG_SCALE} # {raw:.4g}{suffix}",
    }


def _energy_unit_kJ(sim: Sim) -> float | None:
    """Return physical kJ per engine energy unit if the world runs in SI mode."""
    pm = float(getattr(sim.eco, "parcel_moles", 0.0) or 0.0)
    if pm <= 0:
        return None
    for layer in getattr(sim, "layers", ()):
        planet = getattr(layer, "planet", None)
        if isinstance(planet, dict) and "RT_ref_kJ_per_mol" in planet:
            return pm * float(planet["RT_ref_kJ_per_mol"])
    return None


_SYLLABLE_ONSETS = ("", "k", "t", "s", "m", "n", "l", "r", "v", "d", "p", "z", "b", "h", "f", "g")
_SYLLABLE_VOWELS = ("a", "e", "i", "o", "u", "ae", "ia", "ou")
_SYLLABLE_CODAS = ("", "", "n", "r", "l", "s", "k", "m", "t")


def hash_given_name(world_seed: int, agent_id: int) -> str:
    """Deterministic pronounceable name derived from blake2b(world_seed, agent_id)."""
    digest = hashlib.blake2b(f"name|{int(world_seed)}|{int(agent_id)}".encode("utf-8"), digest_size=8).digest()
    n_syl = 2 + (digest[0] & 1)
    parts: list[str] = []
    for s in range(n_syl):
        b0 = digest[(1 + s * 2) % 8]
        b1 = digest[(2 + s * 2) % 8]
        onset = _SYLLABLE_ONSETS[b0 % len(_SYLLABLE_ONSETS)]
        if s > 0 and not onset:
            onset = _SYLLABLE_ONSETS[1 + (b0 % (len(_SYLLABLE_ONSETS) - 1))]
        vowel = _SYLLABLE_VOWELS[b1 % len(_SYLLABLE_VOWELS)]
        coda = _SYLLABLE_CODAS[(b0 ^ b1) % len(_SYLLABLE_CODAS)] if s == n_syl - 1 else ""
        parts.append(onset + vowel + coda)
    return "".join(parts).capitalize()


def _read_decision_trace(sim: Sim, agent_idx: int) -> dict[str, Any]:
    """Read-only view of the last `choose_body` decision trace for `agent_idx`."""
    i = int(agent_idx)
    a = sim.a
    n_elem = int(sim.cfg.n_elements)
    syms = list(sim.chem.element_symbols[:n_elem])
    eunit_kJ = _energy_unit_kJ(sim)

    lim_sym = ""
    if "body" in a:
        _, _, lim_idx = body_status(a["body"][i], a["body_birth"][i])
        lim_sym = syms[lim_idx] if lim_idx < len(syms) else str(lim_idx)

    step_work = getattr(sim, "body_step_work", None)
    demand = float(step_work[i]) if (step_work is not None and float(step_work[i]) > 0.0) else float(sim.cfg.base_metab)
    energy_hours = float(a["energy"][i]) / max(demand, 1e-12)

    t_tick_arr = getattr(sim, "trace_tick", None)
    if t_tick_arr is None or i >= len(t_tick_arr) or int(t_tick_arr[i]) < 0:
        return {
            "tick": None,
            "chosen_idx": None,
            "chosen": None,
            "candidates": [],
            "reason": {
                "limiting_element": lim_sym,
                "energy_hours": float(energy_hours),
            },
        }

    t_lim = int(sim.trace_limiting[i])
    trace_lim_sym = syms[t_lim] if 0 <= t_lim < len(syms) else lim_sym
    trace_hours = float(sim.trace_energy_hours[i])
    count = int(sim.trace_count[i])
    winner = int(sim.trace_winner[i])
    cands: list[dict[str, Any]] = []
    for k in range(count):
        act_id = int(sim.trace_act[i, k])
        mu = float(sim.trace_mu[i, k])
        sig = float(sim.trace_sigma[i, k])
        tx = int(sim.trace_target_x[i, k])
        ty = int(sim.trace_target_y[i, k])
        tid = int(sim.trace_target_id[i, k])
        cid = int(sim.trace_cid[i, k])
        cands.append({
            "act": ACTION_NAME_BY_ID.get(act_id, str(act_id)),
            "expected_kJ": float(mu * eunit_kJ) if eunit_kJ is not None else None,
            "expected_engine": mu,
            "sigma_kJ": float(sig * eunit_kJ) if eunit_kJ is not None else None,
            "target_cell": [tx, ty] if tx >= 0 and ty >= 0 else None,
            "target_id": tid if tid >= 0 else None,
            "cid": cid if cid >= 0 else None,
        })
    chosen = cands[winner] if 0 <= winner < len(cands) else None
    return {
        "tick": int(t_tick_arr[i]),
        "chosen_idx": winner if 0 <= winner < len(cands) else None,
        "chosen": chosen,
        "candidates": cands,
        "reason": {
            "limiting_element": trace_lim_sym,
            "energy_hours": trace_hours,
        },
    }


def derive_agent_stats(sim: Sim, agent_idx: int, generation: int = 0) -> dict[str, Any]:
    """Compute strictly read-only physical SI + reverse-TRPG `x/128 # y` readout."""
    i = int(agent_idx)
    a = sim.a
    if not 0 <= i < len(a["alive"]):
        raise IndexError(f"agent index out of range: {i}")
    genome = a["genome"][i]
    e_raw = float(a["energy"][i])
    health = float(a["health"][i])
    eunit_kJ = _energy_unit_kJ(sim)
    scale_data = load_world_scale()
    org = scale_data["organism"]
    e_cap = float(getattr(sim, "body_energy_cap", np.inf))
    pm = float(getattr(sim.eco, "parcel_moles", 0.0) or parcel_moles())
    n_elem = int(sim.cfg.n_elements)
    syms = list(sim.chem.element_symbols[:n_elem])

    si: dict[str, Any] = {
        "physical_units": bool(getattr(sim.eco, "physical_units", False)),
        "parcel_moles": pm,
        "energy_engine": e_raw,
        "energy_cap_engine": None if not np.isfinite(e_cap) else e_cap,
        "energy_kJ": e_raw * eunit_kJ if eunit_kJ is not None else None,
        "energy_cap_kJ": (e_cap * eunit_kJ if (eunit_kJ is not None and np.isfinite(e_cap)) else None),
        "age_ticks": int(sim.tick - int(a["born"][i])),
        "ticks_per_day": int(getattr(sim.cfg, "ticks_per_day", 24)),
        "cell_edge_m": float(getattr(sim.eco, "cell_edge_m", scale_data["cell_edge_m"])),
    }

    phi = 1.0
    limiting_idx = 0
    limiting_sym = syms[0] if syms else ""
    body_ratios: dict[str, float] = {}
    body_kg_total: float | None = None
    dry_kg: float | None = None
    water_kg: float | None = None

    if "body" in a:
        b_vec = a["body"][i, :n_elem]
        birth_vec = a["body_birth"][i, :n_elem]
        deficit, phi, limiting_idx = body_status(a["body"][i], a["body_birth"][i])
        limiting_sym = syms[limiting_idx] if limiting_idx < len(syms) else str(limiting_idx)
        for e, sym in enumerate(syms):
            if birth_vec[e] > 0:
                body_ratios[sym] = float(b_vec[e] / birth_vec[e])
        elem_mass = np.asarray(sim.body_mass[:n_elem], dtype=np.float64)
        body_kg_total = float(np.sum(b_vec * elem_mass)) * pm / 1000.0
        water_frac = float(org["reference_water_kg"]) / float(org["reference_mass_kg"])
        water_kg = body_kg_total * water_frac
        dry_kg = body_kg_total - water_kg

        tpd = max(1, int(getattr(sim.cfg, "ticks_per_day", 24)))
        step_work = getattr(sim, "body_step_work", None)
        move_work = getattr(sim, "body_move_work", None)
        if step_work is not None and eunit_kJ is not None:
            si["bmr_kJ_per_day"] = float(step_work[i]) * eunit_kJ * tpd
        if move_work is not None and eunit_kJ is not None:
            cell_km = float(si["cell_edge_m"]) / 1000.0
            si["walk_cost_kJ_per_km"] = float(move_work[i]) * eunit_kJ / max(cell_km, 1e-12)

    si.update({
        "elemental_mass_kg": body_kg_total,
        "dry_mass_kg": dry_kg,
        "water_mass_kg": water_kg,
        "phi": float(phi),
        "limiting_element": limiting_sym,
        "body_ratios": body_ratios,
    })

    trpg: dict[str, dict[str, Any]] = {}
    for abbr, gene_idx, label in _TRPG_GENE_AXES:
        raw_t = float(genetics.trait(genome, gene_idx))
        trpg[abbr] = _trpg_entry(float(genome[gene_idx]) / 255.0, raw_t, label)

    e_frac = (e_raw / e_cap) if (np.isfinite(e_cap) and e_cap > 0) else min(1.0, e_raw / max(1.0, float(sim.cfg.base_metab) * 80.0))
    trpg["VIT"] = _trpg_entry(phi * health, body_kg_total if body_kg_total is not None else health, "structural_vitality", "kg" if body_kg_total is not None else "")
    trpg["STA"] = _trpg_entry(e_frac, si["energy_kJ"] if si["energy_kJ"] is not None else e_raw, "energy_store", "kJ" if si["energy_kJ"] is not None else "u")

    cargo = inv.contents(a, i)
    return {
        "agent_idx": i,
        "id": int(a["id"][i]),
        "alive": bool(a["alive"][i]),
        "is_player": bool(a["is_player"][i]),
        "parent": int(a["parent"][i]),
        "generation": int(generation),
        "pos": [int(a["x"][i]), int(a["y"][i])],
        "health": health,
        "effective_health": float(health * phi),
        "kills": int(a["kills"][i]),
        "last_action": int(a["last_action"][i]),
        "last_action_name": ACTION_NAME_BY_ID.get(int(a["last_action"][i]), "unknown"),
        "cargo": {str(int(c)): float(q) for c, q in cargo.items()},
        "cargo_formulas": {str(int(c)): compound_formula(sim, int(c)) for c in cargo},
        "si": si,
        "trpg": trpg,
        "trpg_order": ["VIT", "STA"] + [abbr for abbr, _, _ in _TRPG_GENE_AXES],
    }


def _chunk_prop_counts(cell_snapshot: dict[str, Any]) -> tuple[int, int]:
    """Determine deterministic visual prop counts from cell biomass and roughness."""
    bio = cell_snapshot.get("bio", [0.0, 0.0])
    bio_sum = float(sum(float(b) for b in bio))
    water = bool(cell_snapshot.get("water", False))
    rough = float(cell_snapshot.get("roughness", 0.2))
    flora_n = 0 if bio_sum <= 1e-12 else min(24, max(1, int(np.ceil(np.log1p(bio_sum) * 2.5))))
    rock_n = 0 if water else min(16, max(1, int(round(rough * 12.0))))
    return flora_n, rock_n


def reconstruct_chunk(
    world_seed: int,
    chem_hash: str,
    cx: int,
    cy: int,
    cell_snapshot: dict[str, Any],
    deltas: tuple[dict[str, Any], ...] | list[dict[str, Any]] = (),
    grid_size: int = 16,
) -> dict[str, Any]:
    """Deterministically reconstruct one overworld cell into a local JRPG scene chunk.

    Output depends strictly on `(world_seed, chem_hash, cx, cy, cell_snapshot, deltas, grid_size)`,
    using stateless SplitMix64 streams (completely invariant to chunk visit order).
    Applies `delta_journal` entries in sequence while accounting net mass deltas cleanly.
    """
    if grid_size < 4 or grid_size > 64:
        raise ValueError("grid_size must be between 4 and 64")
    seed = mix_seed("thermobox_chunk_v1", int(world_seed), str(chem_hash), int(cx), int(cy))

    base_elev = float(cell_snapshot.get("elevation", 0.5))
    is_water = bool(cell_snapshot.get("water", False))
    river = float(cell_snapshot.get("river", 0.0))
    roughness = float(cell_snapshot.get("roughness", 0.1))
    raw_liquid = cell_snapshot.get("liquid")
    liquid = float(raw_liquid) if raw_liquid is not None else None
    raw_temp = cell_snapshot.get("temperature_K")
    temp_k = float(raw_temp) if raw_temp is not None else None
    zone_id = int(cell_snapshot.get("zone_label", cell_snapshot.get("zone", 0)))
    zone_name = ZONE_NAMES[zone_id] if 0 <= zone_id < len(ZONE_NAMES) else "unknown"

    tiles: list[list[dict[str, Any]]] = []
    for ly in range(grid_size):
        row: list[dict[str, Any]] = []
        for lx in range(grid_size):
            t_seed = mix_seed(seed, "tile", lx, ly)
            micro = (_unit_float(t_seed, 1) - 0.5) * 0.08 * (0.2 + roughness)
            elev = float(np.clip(base_elev + micro, 0.0, 1.0))
            in_river = (not is_water) and river > 0.25 and abs(lx - grid_size // 2 + round((_unit_float(seed, 50 + ly) - 0.5) * 2.0)) <= 1
            surface = "water" if (is_water or in_river) else "land"
            walkable = not is_water
            row.append({
                "lx": lx,
                "ly": ly,
                "elevation": elev,
                "surface": surface,
                "walkable": walkable,
                "liquid": liquid,
                "temperature_K": temp_k,
            })
        tiles.append(row)

    props: list[dict[str, Any]] = []
    bio = [float(b) for b in cell_snapshot.get("bio", [0.0, 0.0])]
    bio_initial = float(sum(bio))
    flora_n, rock_n = _chunk_prop_counts(cell_snapshot)

    if flora_n > 0 and bio_initial > 0:
        weights = np.array([max(0.05, _unit_float(seed, 1000 + k)) for k in range(flora_n)], dtype=np.float64)
        weights /= weights.sum()
        food_cid = int(cell_snapshot.get("food_cid", -1))
        for k in range(flora_n):
            p_seed = mix_seed(seed, "flora", k)
            lx = int(_unit_float(p_seed, 1) * grid_size) % grid_size
            ly = int(_unit_float(p_seed, 2) * grid_size) % grid_size
            qty = float(bio_initial * weights[k])
            pool_idx = 0 if len(bio) == 1 or _unit_float(p_seed, 3) * bio_initial < bio[0] else 1
            props.append({
                "prop_id": f"flora:{cx}:{cy}:{k}",
                "kind": "flora",
                "pool": pool_idx,
                "cid": food_cid,
                "lx": lx,
                "ly": ly,
                "qty": qty,
                "variant": int(_unit_float(p_seed, 4) * 4),
            })

    for k in range(rock_n):
        p_seed = mix_seed(seed, "rock", k)
        lx = int(_unit_float(p_seed, 1) * grid_size) % grid_size
        ly = int(_unit_float(p_seed, 2) * grid_size) % grid_size
        props.append({
            "prop_id": f"rock:{cx}:{cy}:{k}",
            "kind": "rock",
            "lx": lx,
            "ly": ly,
            "size": 0.4 + 0.8 * _unit_float(p_seed, 3),
            "blocking": bool(_unit_float(p_seed, 4) > 0.5),
        })

    waste_initial: dict[int, float] = {}
    for k, pair in enumerate(cell_snapshot.get("waste", [])):
        cid, qty = int(pair[0]), float(pair[1])
        if cid < 0 or qty <= 0:
            continue
        waste_initial[cid] = waste_initial.get(cid, 0.0) + qty
        p_seed = mix_seed(seed, "drop", k, cid)
        lx = int(_unit_float(p_seed, 1) * grid_size) % grid_size
        ly = int(_unit_float(p_seed, 2) * grid_size) % grid_size
        props.append({
            "prop_id": f"drop:{cx}:{cy}:{k}:{cid}",
            "kind": "waste_drop",
            "cid": cid,
            "qty": qty,
            "lx": lx,
            "ly": ly,
        })

    actors: list[dict[str, Any]] = []
    for ag in cell_snapshot.get("agents", []):
        aid = int(ag["id"])
        a_seed = mix_seed(seed, "actor", aid)
        lx = int(_unit_float(a_seed, 1) * grid_size) % grid_size
        ly = int(_unit_float(a_seed, 2) * grid_size) % grid_size
        actor = dict(ag)
        actor["lx"] = lx
        actor["ly"] = ly
        actors.append(actor)

    # Apply local delta_journal and track exact material conservation
    by_id = {p["prop_id"]: p for p in props}
    bio_taken = 0.0
    taken_by_cid: dict[int, float] = {}
    added_by_cid: dict[int, float] = {}
    applied_deltas = 0

    for seq, raw_d in enumerate(deltas):
        op = str(raw_d.get("op", ""))
        if op == "harvest_flora":
            pid = str(raw_d.get("prop_id", ""))
            req = float(raw_d.get("qty", 0.0))
            prop = by_id.get(pid)
            if prop and prop["kind"] == "flora" and req > 0 and prop["qty"] > 0:
                take = min(req, float(prop["qty"]))
                prop["qty"] = float(prop["qty"]) - take
                bio_taken += take
                applied_deltas += 1
        elif op == "take_drop":
            pid = str(raw_d.get("prop_id", ""))
            req = float(raw_d.get("qty", 0.0))
            prop = by_id.get(pid)
            if prop and prop["kind"] in ("waste_drop", "player_drop") and req > 0 and prop["qty"] > 0:
                take = min(req, float(prop["qty"]))
                cid = int(prop["cid"])
                prop["qty"] = float(prop["qty"]) - take
                taken_by_cid[cid] = taken_by_cid.get(cid, 0.0) + take
                applied_deltas += 1
        elif op == "drop_item":
            cid = int(raw_d.get("cid", -1))
            qty = float(raw_d.get("qty", 0.0))
            if cid >= 0 and qty > 0:
                lx = int(raw_d.get("lx", grid_size // 2)) % grid_size
                ly = int(raw_d.get("ly", grid_size // 2)) % grid_size
                pid = f"pdrop:{cx}:{cy}:{seq}:{cid}"
                prop = {"prop_id": pid, "kind": "player_drop", "cid": cid, "qty": qty, "lx": lx, "ly": ly}
                props.append(prop)
                by_id[pid] = prop
                added_by_cid[cid] = added_by_cid.get(cid, 0.0) + qty
                applied_deltas += 1

    # Remove exhausted dynamic props after accounting
    active_props = [p for p in props if p.get("qty", 1.0) > 1e-12]
    bio_remaining = sum(float(p["qty"]) for p in active_props if p["kind"] == "flora")
    drops_remaining: dict[int, float] = {}
    for p in active_props:
        if p["kind"] in ("waste_drop", "player_drop"):
            c = int(p["cid"])
            drops_remaining[c] = drops_remaining.get(c, 0.0) + float(p["qty"])

    all_cids = set(waste_initial) | set(drops_remaining) | set(taken_by_cid) | set(added_by_cid)
    cid_balance = {
        str(c): float(drops_remaining.get(c, 0.0) + taken_by_cid.get(c, 0.0)
                      - waste_initial.get(c, 0.0) - added_by_cid.get(c, 0.0))
        for c in sorted(all_cids)
    }

    return {
        "schema": "thermobox.chunk.v1",
        "chunk_seed": int(seed),
        "world_seed": int(world_seed),
        "chem_hash": str(chem_hash),
        "coords": [int(cx), int(cy)],
        "grid_size": int(grid_size),
        "zone_id": zone_id,
        "zone_name": zone_name,
        "tiles": tiles,
        "props": active_props,
        "actors": actors,
        "deltas_applied": applied_deltas,
        "conservation": {
            "bio_initial": bio_initial,
            "bio_remaining": bio_remaining,
            "bio_taken": bio_taken,
            "bio_error": float((bio_remaining + bio_taken) - bio_initial),
            "cid_balance_error": cid_balance,
        },
    }


class WorldSession:
    """High-level Godot-facing wrapper around `Sim` with chronicle & local chunk deltas."""

    def __init__(
        self,
        sim: Sim,
        world_seed: int | None = None,
        flags: str | tuple[str, ...] | list[str] | None = None,
        sandbox: bool = False,
    ):
        self.sim = sim
        self.world_seed = int(world_seed if world_seed is not None else getattr(sim.cfg, "seed", 1))
        self.chem_hash = chem_fingerprint(sim)
        self._flags = flags
        self.sandbox_mode: bool = bool(sandbox)
        self.steward_energy: float = 100.0
        self.steward_energy_max: float = 200.0
        self._equilibrium_streak: int = 0
        self._completed_milestones: set[str] = set()
        self._newly_completed_milestones: list[dict[str, Any]] = []
        self.ai_director = AIDirector()
        self._genesis_lore: dict[str, Any] | None = None
        self.lineage: dict[int, int] = {}
        self.lineage_parents: dict[int, list[int]] = {}
        self.founder: dict[int, int] = {}
        self.generations: dict[int, int] = {}
        self.sim.record_decision_trace = True
        self.delta_journal: dict[tuple[int, int], list[dict[str, Any]]] = {}
        self.cell_temp_offsets: dict[tuple[int, int], float] = {}
        self._catalog_cids: set[int] = set(range(int(getattr(sim.chem, "n_compounds", 0))))
        self._compound_summary_cache: dict[int, dict[str, Any]] = {}
        self.milestones: list[dict[str, Any]] = []
        self.chronicle: list[dict[str, Any]] = []
        self._max_gen_recorded: int = 0
        self._agent_shape_cache: dict[int, tuple[float, dict[str, Any]]] = {}
        self._last_known_cell: dict[int, tuple[int, int]] = {}
        self.notes: list[str] = []
        self._event_cursor = len(getattr(sim, "events", []))
        self._seen_trade_keys: set[tuple[Any, ...]] = set()
        self.tracker = LifeTracker(generation=1)
        if _find_matter_layer(sim) is not None or hasattr(sim, "_bridge_journal_escrow"):
            _ensure_bridge_sim(sim)
        if getattr(sim, "player", None) is not None:
            pv = sim.player_view()
            self.tracker.pid = pv.get("id")
            self.tracker.observe(pv, [], [], pv.get("id"))
        self._sync_lineage()
        if self.generations:
            self._max_gen_recorded = max(self.generations.values(), default=0)

    @classmethod
    def create(
        cls,
        *,
        seed: int = 1,
        size: str = "small",
        agents: int | None = None,
        with_player: bool = True,
        extra_args: list[str] | None = None,
        flags: str | tuple[str, ...] | list[str] | None = None,
        sandbox: bool = False,
    ) -> "WorldSession":
        """Create a playable world using the standard `play.py` configuration builder."""
        import play
        from .worldgen import generate_world

        flag_tokens = _parse_flags(flags)
        is_legacy = bool(extra_args and "--legacy" in extra_args)
        post_flags = () if is_legacy else ("modifiers", "matter_effects", "matter", "diurnal", "sexes", "climate", "blocks")
        post_tokens = [t for t in flag_tokens if t in post_flags]
        other_tokens = [t for t in flag_tokens if t not in post_flags]

        if not with_player and not extra_args and not other_tokens:
            kw: dict[str, Any] = {}
            if agents is not None:
                kw["n_agents"] = int(agents)
                kw["max_agents"] = max(4 * int(agents), int(agents) + 1)
            cfg = generate_world(int(seed), str(size), **kw)
            sim = Sim(cfg, thermodynamics=cfg.thermodynamics)
            if post_tokens:
                _attach_world_flags(sim, post_tokens)
            return cls(sim, world_seed=int(seed), flags=flags, sandbox=sandbox)

        parser = play.build_parser()
        argv = ["--seed", str(seed), "--size", str(size)]
        if agents is not None:
            argv += ["--agents", str(agents)]
        if is_legacy and flags is not None:
            argv += ["--flags", ",".join(flag_tokens) if flag_tokens else "none"]
        elif other_tokens:
            argv += ["--flags", ",".join(other_tokens)]
        if extra_args:
            argv.extend(extra_args)
        args = parser.parse_args(argv)
        game = play.build_game(args, parser)
        if not with_player and getattr(game.sim, "player", None) is not None:
            game.sim.a["is_player"][game.sim.player] = False
            game.sim.player = None
        if post_tokens:
            _attach_world_flags(game.sim, post_tokens)
        return cls(game.sim, world_seed=int(seed), flags=flags, sandbox=sandbox)

    @classmethod
    def from_sim(cls, sim: Sim) -> "WorldSession":
        return cls(sim)

    def save(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        self.sim.save(out)
        sidecar = out.with_suffix(out.suffix + ".bridge.json")
        escrow = {
            str(k): float(v)
            for k, v in getattr(self.sim, "_bridge_journal_escrow", {}).items()
            if abs(float(v)) > 0.0
        }
        c_atoms = getattr(self.sim, "_bridge_creative_atoms", None)
        meta: dict[str, Any] = {
            "world_seed": self.world_seed,
            "chem_hash": self.chem_hash,
            "flags": _json_scalar(self._flags),
            "generations": {str(k): int(v) for k, v in self.generations.items()},
            "lineage": {str(k): int(v) for k, v in self.lineage.items()},
            "lineage_parents": {str(k): [int(p) for p in v] for k, v in self.lineage_parents.items()},
            "founder": {str(k): int(v) for k, v in self.founder.items()},
            "milestones": self.milestones[-256:],
            "chronicle": self.chronicle[-4096:],
            "max_gen_recorded": int(self._max_gen_recorded),
            "diurnal_cycle": bool(getattr(self.sim, "diurnal_cycle", False)),
            "climate": bool(getattr(self.sim.cfg, "climate", False)),
            "notes": self.notes[-64:],
            "tracker": _json_scalar(self.tracker.to_dict()),
            "delta_journal": {f"{cx},{cy}": entries for (cx, cy), entries in self.delta_journal.items()},
            "cell_temp_offsets": {f"{cx},{cy}": float(v) for (cx, cy), v in self.cell_temp_offsets.items() if abs(float(v)) > 0.0},
            "catalog_cids": sorted(int(c) for c in self._catalog_cids),
            "bridge_escrow": escrow,
            "bridge_creative_H": float(getattr(self.sim, "_bridge_creative_H", 0.0)),
            "bridge_mineral_H": float(getattr(self.sim, "_bridge_mineral_H", 0.0)),
            "steward": {
                "sandbox": bool(self.sandbox_mode),
                "energy": float(self.steward_energy),
                "max_energy": float(self.steward_energy_max),
                "equilibrium_streak": int(self._equilibrium_streak),
                "completed_milestones": sorted(self._completed_milestones),
            },
        }
        if c_atoms is not None:
            meta["bridge_creative_atoms"] = [float(x) for x in np.asarray(c_atoms, dtype=np.float64).tolist()]
        sidecar.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return out

    @classmethod
    def load(cls, path: str | Path) -> "WorldSession":
        p = Path(path)
        sim = Sim.load(p)
        session = cls(sim)
        sidecar = p.with_suffix(p.suffix + ".bridge.json")
        if sidecar.exists():
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
            session.world_seed = int(meta.get("world_seed", session.world_seed))
            session._flags = meta.get("flags", None)
            for k, v in meta.get("generations", {}).items():
                session.generations[int(k)] = int(v)
            for k, v in meta.get("lineage", {}).items():
                session.lineage[int(k)] = int(v)
            for k, v in meta.get("lineage_parents", {}).items():
                session.lineage_parents[int(k)] = [int(p) for p in v]
            for k, v in meta.get("founder", {}).items():
                session.founder[int(k)] = int(v)
            session.milestones = list(meta.get("milestones", []))[-256:]
            session.chronicle = list(meta.get("chronicle", []))[-4096:]
            session._max_gen_recorded = int(meta.get("max_gen_recorded", session._max_gen_recorded))
            if meta.get("diurnal_cycle", False):
                sim.diurnal_cycle = True
            if meta.get("climate", False):
                sim.cfg.climate = True
                if getattr(sim, "climate_state", None) is None:
                    sim._init_climate()
            session.notes = list(meta.get("notes", []))[-64:]
            if "tracker" in meta:
                session.tracker = LifeTracker.from_dict(meta["tracker"])
            session._sync_lineage()
            for key, entries in meta.get("delta_journal", {}).items():
                cx_s, cy_s = key.split(",")
                session.delta_journal[(int(cx_s), int(cy_s))] = list(entries)
            for key, val in meta.get("cell_temp_offsets", {}).items():
                cx_s, cy_s = key.split(",")
                session.cell_temp_offsets[(int(cx_s), int(cy_s))] = float(val)
            if "catalog_cids" in meta:
                session._catalog_cids = {int(c) for c in meta["catalog_cids"]}
            session._sync_catalog_cids()
            escrow = meta.get("bridge_escrow", {})
            c_atoms = meta.get("bridge_creative_atoms", None)
            c_h = float(meta.get("bridge_creative_H", 0.0))
            m_h = float(meta.get("bridge_mineral_H", 0.0))
            if escrow or c_atoms is not None or c_h != 0.0 or m_h != 0.0 or _find_matter_layer(sim) is not None:
                _ensure_bridge_sim(sim)
                if escrow:
                    sim._bridge_journal_escrow = {int(k): float(v) for k, v in escrow.items()}
                if c_atoms is not None:
                    sim._bridge_creative_atoms = np.asarray(c_atoms, dtype=np.float64)
                if c_h != 0.0:
                    sim._bridge_creative_H = c_h
                if m_h != 0.0:
                    sim._bridge_mineral_H = m_h
            st_meta = meta.get("steward")
            if isinstance(st_meta, dict):
                session.sandbox_mode = bool(st_meta.get("sandbox", False))
                session.steward_energy = float(st_meta.get("energy", 100.0))
                session.steward_energy_max = float(st_meta.get("max_energy", 200.0))
                session._equilibrium_streak = int(st_meta.get("equilibrium_streak", 0))
                session._completed_milestones = {str(x) for x in st_meta.get("completed_milestones", [])}
        return session

    def _replace_with(self, other: "WorldSession") -> dict[str, Any]:
        self.sim = other.sim
        self.world_seed = other.world_seed
        self.chem_hash = other.chem_hash
        self._flags = other._flags
        self.lineage = other.lineage
        self.lineage_parents = other.lineage_parents
        self.founder = other.founder
        self.generations = other.generations
        self.delta_journal = other.delta_journal
        self.cell_temp_offsets = other.cell_temp_offsets
        self._catalog_cids = set(other._catalog_cids)
        self._compound_summary_cache = dict(other._compound_summary_cache)
        self.milestones = other.milestones
        self.chronicle = other.chronicle
        self._max_gen_recorded = other._max_gen_recorded
        self._agent_shape_cache = dict(other._agent_shape_cache)
        self._last_known_cell = dict(other._last_known_cell)
        self.notes = other.notes
        self.tracker = other.tracker
        self._event_cursor = len(self.sim.events)
        self._seen_trade_keys = set()
        self.sandbox_mode = bool(other.sandbox_mode)
        self.steward_energy = float(other.steward_energy)
        self.steward_energy_max = float(other.steward_energy_max)
        self._equilibrium_streak = int(other._equilibrium_streak)
        self._completed_milestones = set(other._completed_milestones)
        self._newly_completed_milestones = list(other._newly_completed_milestones)
        return self.status_summary()

    def load_in_place(self, path: str | Path) -> dict[str, Any]:
        """Reload checkpoint `.npz` + sidecar into this active session (for Godot F9 Load)."""
        return self._replace_with(self.load(path))

    def _sync_lineage(self) -> None:
        a = self.sim.a
        pedigree = getattr(self.sim, "pedigree", None)
        parents_pair = getattr(self.sim, "parents_pair", None)
        for i in np.flatnonzero(a["alive"]).tolist():
            aid = int(a["id"][i])
            pid = int(a["parent"][i])
            p2 = -1
            if pedigree is not None and aid in pedigree:
                p1, p2 = int(pedigree[aid][0]), int(pedigree[aid][1])
                if p1 >= 0:
                    pid = p1
            elif parents_pair is not None and i < len(parents_pair):
                p1, p2 = int(parents_pair[i, 0]), int(parents_pair[i, 1])
                if p1 >= 0:
                    pid = p1
            plist = [p for p in (pid, p2) if p >= 0]
            if aid not in self.lineage:
                self.lineage[aid] = pid
            if aid not in self.lineage_parents or (len(plist) > len(self.lineage_parents[aid])):
                self.lineage_parents[aid] = plist
            if aid not in self.generations:
                if not plist:
                    self.generations[aid] = 0
                else:
                    self.generations[aid] = max(self.generations.get(p, 0) for p in plist) + 1
            if aid not in self.founder:
                if pid < 0:
                    self.founder[aid] = aid
                else:
                    self.founder[aid] = self.founder.get(pid, pid)

    def _founder_of(self, agent_id: int) -> int:
        aid = int(agent_id)
        if aid in self.founder:
            return self.founder[aid]
        curr = aid
        seen = set()
        while curr in self.lineage and self.lineage[curr] >= 0 and curr not in seen:
            seen.add(curr)
            curr = self.lineage[curr]
        self.founder[aid] = curr
        return curr

    def agent_label(self, agent_id: int) -> str:
        """Deterministic display label: `<Given>` for founder, `<Given> <FounderName>` for descendants."""
        aid = int(agent_id)
        fid = self._founder_of(aid)
        given = hash_given_name(self.world_seed, aid)
        if fid == aid:
            return given
        return f"{given} {hash_given_name(self.world_seed, fid)}"

    def generation_of(self, agent_id: int) -> int:
        return int(self.generations.get(int(agent_id), 0))

    def _geo_layer(self):
        for layer in getattr(self.sim, "layers", ()):
            if hasattr(layer, "terrain") and hasattr(layer, "planet"):
                return layer
        return None

    def _solar_clock(self) -> dict[str, Any]:
        """Compute current hour, day, season_phase, and 3D sun_dir from sim.tick & planet params."""
        tpd = max(1, int(getattr(self.sim.cfg, "ticks_per_day", 24)))
        tick = int(self.sim.tick)
        hour = int(tick % tpd)
        day = int(tick // tpd)
        hour_frac = float(hour) / float(tpd)
        geo = self._geo_layer()
        params = geo.planet.get("params", {}) if (geo is not None and isinstance(geo.planet, dict)) else {}
        tilt_deg = float(params.get("tilt_deg", 23.44))
        year_days = float(params.get("year_length_days", 365.2422))
        season_phase = (float(tick) / (float(tpd) * max(1.0, year_days))) % 1.0
        sun_dir = list(planet_gen.sun_direction(hour_frac, season_phase, tilt_deg))
        return {
            "hour": hour,
            "day": day,
            "season_phase": float(season_phase),
            "sun_dir": sun_dir,
        }

    def _agent_cell_by_id(self, aid: int) -> tuple[int, int]:
        a = self.sim.a
        matches = np.flatnonzero(a["id"] == int(aid))
        if matches.size > 0:
            idx = int(matches[0])
            cx, cy = int(a["x"][idx]), int(a["y"][idx])
            self._last_known_cell[int(aid)] = (cx, cy)
            return cx, cy
        return self._last_known_cell.get(int(aid), (0, 0))

    def _agent_world_xz(
        self,
        aid: int,
        cx: int,
        cy: int,
        tick: int,
        act: int = -1,
        target_cx: int = -1,
        target_cy: int = -1,
    ) -> tuple[float, float]:
        cell_edge = float(getattr(self.sim.eco, "cell_edge_m", 1000.0))
        s = mix_seed(int(aid), int(tick), "pos")
        ux = _unit_float(s, 1)
        uz = _unit_float(s, 2)
        x_m = cx * cell_edge + (0.15 + 0.70 * ux) * cell_edge
        z_m = cy * cell_edge + (0.15 + 0.70 * uz) * cell_edge
        if act == A_MOVE and target_cx >= 0 and target_cy >= 0 and (target_cx != cx or target_cy != cy):
            dx = max(-1, min(1, int(target_cx) - int(cx)))
            dz = max(-1, min(1, int(target_cy) - int(cy)))
            x_m = min((cx + 1) * cell_edge - 20.0, max(cx * cell_edge + 20.0, x_m + 0.40 * cell_edge * dx))
            z_m = min((cy + 1) * cell_edge - 20.0, max(cy * cell_edge + 20.0, z_m + 0.40 * cell_edge * dz))
        elif act == A_HARVEST:
            rs = mix_seed(self.world_seed, cx, cy, "resource_anchor")
            rx = cx * cell_edge + (0.20 + 0.60 * _unit_float(rs, 1)) * cell_edge
            rz = cy * cell_edge + (0.20 + 0.60 * _unit_float(rs, 2)) * cell_edge
            x_m = 0.70 * x_m + 0.30 * rx
            z_m = 0.70 * z_m + 0.30 * rz
        elif act in (A_OFFER, A_ACCEPT):
            x_m = 0.70 * x_m + 0.30 * ((cx + 0.5) * cell_edge)
            z_m = 0.70 * z_m + 0.30 * ((cy + 0.5) * cell_edge)
        return float(x_m), float(z_m)

    def _append_note(self, text: str) -> None:
        self.notes.append(text)
        if len(self.notes) > 64:
            self.notes = self.notes[-64:]

    def _collect_tick_telemetry(self, prev_pid: int | None, queued_act: int | None) -> None:
        fresh = self.sim.events[self._event_cursor:]
        self._event_cursor = len(self.sim.events)
        for ev in fresh:
            typ = ev.get("type")
            if typ in ("birth", "death", "player_join", "player_succession", "body_trade"):
                self.milestones.append(_json_scalar(ev))
                if len(self.milestones) > 256:
                    self.milestones = self.milestones[-256:]
            detail = ev.get("detail") or {}
            ag = ev.get("agent")
            ev_tick = int(ev.get("tick", self.sim.tick))
            if typ in ("birth", "death", "body_trade") and ag is not None:
                aid = int(ag)
                cx, cy = self._agent_cell_by_id(aid)
                x_m, z_m = self._agent_world_xz(aid, cx, cy, ev_tick)
                if typ == "birth":
                    raw_parents = detail.get("parents") if isinstance(detail, dict) else None
                    if isinstance(raw_parents, list) and raw_parents:
                        parents = [int(p) for p in raw_parents if int(p) >= 0]
                    else:
                        pid = int(detail.get("parent", -1)) if isinstance(detail, dict) else -1
                        parents = [pid] if pid >= 0 else []
                    gen = self.generation_of(aid)
                    lbl = self.agent_label(aid)
                    p_lbls = [self.agent_label(p) for p in parents]
                    self.chronicle.append({
                        "tick": ev_tick,
                        "type": "birth",
                        "agent": aid,
                        "label": lbl,
                        "parents": parents,
                        "parent_labels": p_lbls,
                        "gen": gen,
                        "cx": cx,
                        "cy": cy,
                        "x_m": x_m,
                        "z_m": z_m,
                    })
                    if gen > self._max_gen_recorded:
                        self._max_gen_recorded = gen
                        self.chronicle.append({
                            "tick": ev_tick,
                            "type": "gen_record",
                            "agent": aid,
                            "label": lbl,
                            "parents": parents,
                            "parent_labels": p_lbls,
                            "gen": gen,
                            "cx": cx,
                            "cy": cy,
                            "x_m": x_m,
                            "z_m": z_m,
                        })
                elif typ == "death":
                    cause = str(detail.get("cause", "unknown")) if isinstance(detail, dict) else "unknown"
                    self.chronicle.append({
                        "tick": ev_tick,
                        "type": "death",
                        "agent": aid,
                        "label": self.agent_label(aid),
                        "cause": cause,
                        "cx": cx,
                        "cy": cy,
                        "x_m": x_m,
                        "z_m": z_m,
                    })
                elif typ == "body_trade" and isinstance(detail, dict):
                    who = [int(x) for x in detail.get("ids", [aid])]
                    what = [int(c) for c in detail.get("cids", [])]
                    how_much = [float(q) for q in detail.get("quantities", [])]
                    self.chronicle.append({
                        "tick": ev_tick,
                        "type": "trade",
                        "who": who,
                        "who_labels": [self.agent_label(w) for w in who],
                        "what": what,
                        "formulas": [compound_formula(self.sim, c) for c in what],
                        "how_much": how_much,
                        "kin_r": float(detail.get("kin_r", 0.0)),
                        "is_kin_gift": bool(detail.get("is_kin_gift", False)),
                        "cx": cx,
                        "cy": cy,
                        "x_m": x_m,
                        "z_m": z_m,
                    })
                if len(self.chronicle) > 4096:
                    self.chronicle = self.chronicle[-4096:]
            elif typ in ("lightning", "fire_start", "fire_out") and "cell" in ev:
                cell = int(ev["cell"])
                w = max(1, int(self.sim.cfg.width))
                cx = int(ev.get("cx", cell % w))
                cy = int(ev.get("cy", cell // w))
                cell_edge = float(getattr(self.sim.eco, "cell_edge_m", 1000.0))
                entry: dict[str, Any] = {
                    "tick": ev_tick,
                    "type": typ,
                    "kind": typ,
                    "cell": cell,
                    "cx": cx,
                    "cy": cy,
                    "x_m": (cx + 0.5) * cell_edge,
                    "z_m": (cy + 0.5) * cell_edge,
                }
                for k in ("cape_J_kg", "energy_J", "fuel_mol", "heat_J", "T_K"):
                    if k in ev:
                        entry[k] = float(ev[k])
                self.chronicle.append(entry)
                if len(self.chronicle) > 4096:
                    self.chronicle = self.chronicle[-4096:]
            if prev_pid is not None and isinstance(detail, dict):
                if typ == "birth" and detail.get("parent") == prev_pid and ag != prev_pid:
                    self._append_note(f"t={self.sim.tick}: Child #{ag} born!")
                elif typ == "death" and ag == prev_pid:
                    self._append_note(f"t={self.sim.tick}: Died ({detail.get('cause', 'unknown')}).")
                elif typ == "player_succession":
                    self._append_note(f"t={self.sim.tick}: Succeeded by #{ag}.")
                elif typ in ("react", "explore") and ag == prev_pid:
                    self._append_note(f"t={self.sim.tick}: {typ} -> recipe #{detail.get('reaction', '?')}.")
                elif typ == "seize" and ag == prev_pid:
                    self._append_note(f"t={self.sim.tick}: Seized #{detail.get('victim', '?')} ({detail.get('outcome', '')}).")
                elif typ == "seize" and detail.get("victim") == prev_pid:
                    self._append_note(f"t={self.sim.tick}: Attacked by #{ag} ({detail.get('outcome', '')}).")

        trades_win = list(getattr(self.sim, "trades_window", []))
        for tr in trades_win:
            try:
                tkey = (int(tr.tick), int(tr.a_id), int(tr.b_id), int(tr.a_cid), int(tr.b_cid),
                        round(float(tr.a_qty), 6), round(float(tr.b_qty), 6))
            except (TypeError, ValueError, AttributeError):
                continue
            if tkey in self._seen_trade_keys:
                continue
            self._seen_trade_keys.add(tkey)
            if len(self._seen_trade_keys) > 2048:
                self._seen_trade_keys.clear()
            if prev_pid is not None and (tr.a_id == prev_pid or tr.b_id == prev_pid):
                other = tr.b_id if tr.a_id == prev_pid else tr.a_id
                give_c, give_q = (tr.a_cid, tr.a_qty) if tr.a_id == prev_pid else (tr.b_cid, tr.b_qty)
                get_c, get_q = (tr.b_cid, tr.b_qty) if tr.a_id == prev_pid else (tr.a_cid, tr.a_qty)
                self._append_note(
                    f"t={self.sim.tick}: Traded {give_q:.2f} {compound_formula(self.sim, give_c)} "
                    f"for {get_q:.2f} {compound_formula(self.sim, get_c)} with #{other}."
                )

        if self.sim.player is not None:
            pv = self.sim.player_view()
            self.tracker.observe(
                pv, fresh, trades_win, pv.get("id"),
                ate=(queued_act == A_CONSUME),
            )

    def step(self, n: int = 1, _queued_act: int | None = None) -> dict[str, Any]:
        """Advance `n` simulation ticks and return compact tick summary."""
        steps = max(0, int(n))
        for k in range(steps):
            prev_pid = int(self.sim.a["id"][self.sim.player]) if self.sim.player is not None else None
            self.sim.step()
            self._sync_lineage()
            self._collect_tick_telemetry(prev_pid, _queued_act if k == 0 else None)
            if not self.sandbox_mode:
                self.steward_energy = min(self.steward_energy_max, self.steward_energy + 1.5)
            self._evaluate_steward_milestones()
        return self.status_summary()

    def _steward_milestone_specs(self) -> list[tuple[str, int, float]]:
        return [
            ("first_spark", 100, 25.0),
            ("first_barter", 15, 30.0),
            ("gen_3", 3, 35.0),
            ("market_pulse", 100, 40.0),
            ("gen_6", 6, 50.0),
            ("equilibrium", 30, 75.0),
        ]

    def _evaluate_steward_milestones(self) -> None:
        a = self.sim.a
        alive_idx = np.flatnonzero(a["alive"])
        alive_n = int(len(alive_idx))
        if alive_n >= 120:
            self._equilibrium_streak += 1
        else:
            self._equilibrium_streak = 0
        gens = [self.generation_of(int(a["id"][i])) for i in alive_idx.tolist()]
        max_gen = max(gens, default=0)
        trades_n = int(getattr(self.sim, "trades_total", 0))
        progress_map = {
            "first_spark": alive_n,
            "first_barter": trades_n,
            "gen_3": max_gen,
            "market_pulse": trades_n,
            "gen_6": max_gen,
            "equilibrium": self._equilibrium_streak,
        }
        for mid, target, reward in self._steward_milestone_specs():
            if mid in self._completed_milestones:
                continue
            if progress_map.get(mid, 0) >= target:
                self._completed_milestones.add(mid)
                if not self.sandbox_mode:
                    self.steward_energy = min(self.steward_energy_max, self.steward_energy + reward)
                w = max(1, int(self.sim.cfg.width))
                h = max(1, int(self.sim.cfg.height))
                cell_edge = float(getattr(self.sim.eco, "cell_edge_m", 1000.0))
                if len(alive_idx) > 0:
                    cx = int(a["x"][alive_idx[0]])
                    cy = int(a["y"][alive_idx[0]])
                else:
                    cx, cy = w // 2, h // 2
                ev = {
                    "tick": int(self.sim.tick),
                    "type": "milestone",
                    "milestone_id": mid,
                    "reward": float(reward),
                    "cx": cx,
                    "cy": cy,
                    "x_m": (cx + 0.5) * cell_edge,
                    "z_m": (cy + 0.5) * cell_edge,
                }
                self._newly_completed_milestones.append(ev)
                self.chronicle.append(ev)
                if len(self.chronicle) > 4096:
                    self.chronicle = self.chronicle[-4096:]

    def _dominant_limiting_element(self) -> str:
        a = self.sim.a
        alive_idx = np.flatnonzero(a["alive"])
        if len(alive_idx) == 0 or "body" not in a or "body_birth" not in a:
            return ""
        syms = list(self.sim.chem.element_symbols[:int(self.sim.cfg.n_elements)])
        counts: dict[str, int] = {}
        for idx in alive_idx.tolist():
            _, phi, lim = body_status(a["body"][idx], a["body_birth"][idx])
            if phi < 0.9995 and 0 <= int(lim) < len(syms):
                sym = syms[int(lim)]
                counts[sym] = counts.get(sym, 0) + 1
        if not counts:
            return ""
        return max(counts.items(), key=lambda kv: kv[1])[0]

    def _steward_summary(self) -> dict[str, Any]:
        a = self.sim.a
        alive_idx = np.flatnonzero(a["alive"])
        alive_n = int(len(alive_idx))
        gens = [self.generation_of(int(a["id"][i])) for i in alive_idx.tolist()]
        max_gen = max(gens, default=0)
        trades_n = int(getattr(self.sim, "trades_total", 0))
        progress_map = {
            "first_spark": alive_n,
            "first_barter": trades_n,
            "gen_3": max_gen,
            "market_pulse": trades_n,
            "gen_6": max_gen,
            "equilibrium": self._equilibrium_streak,
        }
        ms_list: list[dict[str, Any]] = []
        for mid, target, reward in self._steward_milestone_specs():
            done = mid in self._completed_milestones
            prog = target if done else min(target, int(progress_map.get(mid, 0)))
            ms_list.append({
                "id": mid,
                "done": done,
                "progress": prog,
                "target": target,
                "reward": float(reward),
            })
        return {
            "energy": float(self.steward_energy),
            "max_energy": float(self.steward_energy_max),
            "sandbox": bool(self.sandbox_mode),
            "limiting_element": self._dominant_limiting_element(),
            "equilibrium_streak": int(self._equilibrium_streak),
            "milestones": ms_list,
            "completed_count": len(self._completed_milestones),
            "total_count": len(ms_list),
            "just_completed": list(self._newly_completed_milestones[-4:]),
        }

    def _star_T_eff_K(self) -> float:
        geo = self._geo_layer()
        if geo is not None and isinstance(geo.planet, dict):
            star = geo.planet.get("star")
            if isinstance(star, dict) and star.get("T_eff_K") is not None:
                return float(star["T_eff_K"])
            params = geo.planet.get("params", {})
            if params.get("star_T_eff_K") is not None:
                return float(params["star_T_eff_K"])
        return 5772.0

    def _atm_tau_550(self) -> float:
        geo = self._geo_layer()
        if geo is not None and isinstance(geo.planet, dict):
            atm = geo.planet.get("atmosphere")
            if isinstance(atm, dict) and atm.get("tau_550") is not None:
                return float(atm["tau_550"])
        return 0.097

    def _planet_T_range(self) -> list[float] | None:
        geo = self._geo_layer()
        if geo is not None and isinstance(geo.planet, dict):
            tr = geo.planet.get("T_range")
            if isinstance(tr, (list, tuple)) and len(tr) == 2:
                return [float(tr[0]), float(tr[1])]
            if "T_K" in geo.planet:
                tk = np.asarray(geo.planet["T_K"], dtype=np.float64)
                if tk.size > 0:
                    return [float(np.min(tk)), float(np.max(tk))]
        return None

    def _solar_optics(self, clk: dict[str, Any]) -> dict[str, Any]:
        t_eff = self._star_T_eff_K()
        tau_550 = self._atm_tau_550()
        sun_y = float(clk["sun_dir"][1]) if len(clk.get("sun_dir", ())) >= 2 else 0.707
        elev_deg = max(1.0, math.degrees(math.asin(max(-1.0, min(1.0, sun_y)))))
        return {
            "T_eff_K": t_eff,
            "sun_rgb": optics.sun_rgb(t_eff),
            "sky_rgb": optics.sky_rgb(elev_deg, T_eff_K=t_eff, tau_550=tau_550),
        }

    def _block_stats_summary(self) -> dict[str, Any] | None:
        s = self.sim
        bs = getattr(s, "block_stats", None)
        ms = getattr(s, "matter_state", None)
        if not bool(getattr(s.cfg, "blocks", False)) and bs is None:
            return None
        bs_dict = bs if isinstance(bs, dict) else {}
        if ms is not None:
            mask = (ms.cm_cid >= 0) & (ms.cm_qty > 0.0)
            cells = np.unique(np.nonzero(mask)[0]) if mask.any() else np.zeros(0, dtype=np.int64)
            temps = np.array([ms.cell_mean_temp(int(c)) for c in cells], dtype=np.float64) if cells.size else np.zeros(0)
            air = ms.cell_temp[cells] if cells.size else np.zeros(0)
            hot = (temps > air + 1e-6) if temps.size else np.zeros(0, dtype=bool)
            dep_mass = float(ms.total_deposited_mass(s.chem))
            dep_cells = int(cells.size)
            hot_cells = int(hot.sum()) if hot.size else 0
        else:
            dep_mass = float(bs_dict.get("deposited_mass", 0.0))
            dep_cells = int(bs_dict.get("deposited_cells", 0))
            hot_cells = int(bs_dict.get("hot_cells", 0))
        pm = float(getattr(s.eco, "parcel_moles", 0.0) or parcel_moles())
        return {
            "enabled": bool(getattr(s.cfg, "blocks", False)),
            "deposited_mass": dep_mass,
            "deposited_mass_kg": dep_mass * (pm / 1000.0),
            "deposited_cells": dep_cells,
            "hot_cells": hot_cells,
            "opcodes": {str(k): int(v) for k, v in dict(bs_dict.get("opcodes", {})).items()},
        }

    def status_summary(self) -> dict[str, Any]:
        a = self.sim.a
        alive = np.flatnonzero(a["alive"])
        gens = [self.generation_of(int(a["id"][i])) for i in alive.tolist()]
        led = self.sim.ledger()
        clk = self._solar_clock()
        sol_opt = self._solar_optics(clk)
        t_range = self._planet_T_range()
        return {
            "schema": "thermobox.status.v1",
            "tick": int(self.sim.tick),
            "hour": clk["hour"],
            "day": clk["day"],
            "season_phase": clk["season_phase"],
            "sun_dir": clk["sun_dir"],
            "star": {"T_eff_K": sol_opt["T_eff_K"]},
            "sun_rgb": sol_opt["sun_rgb"],
            "sky_rgb": sol_opt["sky_rgb"],
            "T_range": t_range,
            "planet": {
                "params": {"gravity_m_s2": self._planet_gravity_m_s2()},
                "T_range": t_range,
            },
            "alive": int(len(alive)),
            "births": int(self.sim.births),
            "deaths": int(self.sim.deaths),
            "violent_deaths": int(self.sim.violent_deaths),
            "trades_total": int(self.sim.trades_total),
            "max_generation": max(gens, default=0),
            "mean_generation": float(np.mean(gens)) if gens else 0.0,
            "mean_energy": float(a["energy"][alive].mean()) if len(alive) else 0.0,
            "ledger": {
                "mass_drift": float(led["mass_drift"]),
                "max_elem_rel_err": float(max(abs(x) for x in led["element_relative_error"])),
                "energy_balance_err": float(led["energy_balance_err"]),
                # Energy turnover the residual is measured against (J-scale of the books).
                "energy_turnover": float(abs(led.get("energy_in", 0.0)) + abs(led.get("energy_heat", 0.0))),
            },
            "recent_milestones": _json_scalar(self.milestones[-12:]),
            "block_stats": self._block_stats_summary(),
            "steward": self._steward_summary(),
        }

    def overworld_snapshot(self) -> dict[str, Any]:
        """Full JSON-serializable JRPG overworld state (terrain, climate, biology, agents)."""
        s = self.sim
        w, h = int(s.cfg.width), int(s.cfg.height)
        geo = self._geo_layer()
        terrain_payload: dict[str, Any] = {}
        planet_payload: dict[str, Any] = {}
        if geo is not None:
            t = geo.terrain
            for key in ("elevation", "river", "roughness", "temperature", "moisture", "temperature_K", "insol", "liquid"):
                if key in t:
                    terrain_payload[key] = np.asarray(t[key], dtype=np.float64).tolist()
            for key in ("water", "coast"):
                if key in t:
                    terrain_payload[key] = np.asarray(t[key], dtype=bool).tolist()
            for key in ("biome", "zone_label"):
                if key in t:
                    terrain_payload[key] = np.asarray(t[key], dtype=np.int32).tolist()
            terrain_payload["mineral_rgb"] = self._cell_mineral_rgb_grid()
            pl = geo.planet
            t_range = self._planet_T_range()
            mean_t = pl.get("mean_T_K", t_range.get("T_mean_K") if isinstance(t_range, dict) else None)
            min_t = pl.get("T_min_K", t_range.get("T_min_K") if isinstance(t_range, dict) else mean_t)
            max_t = pl.get("T_max_K", t_range.get("T_max_K") if isinstance(t_range, dict) else mean_t)
            planet_payload = {
                "solvent": _json_scalar(pl.get("solvent", {})),
                "life": _json_scalar(pl.get("life", {})),
                "star": _json_scalar(pl.get("star", {})),
                "atmosphere": _json_scalar(pl.get("atmosphere", {})),
                "mean_T_K": float(mean_t) if mean_t is not None else None,
                "T_min_K": float(min_t) if min_t is not None else None,
                "T_max_K": float(max_t) if max_t is not None else None,
                "T_range": _json_scalar(pl.get("T_range", t_range)),
                "params": _json_scalar(pl.get("params", {})),
                "summary": _json_scalar(pl.get("summary", {})),
            }
        a = s.a
        alive = np.flatnonzero(a["alive"])
        density = np.zeros((h, w), dtype=np.int32)
        agents: list[dict[str, Any]] = []
        for idx in alive.tolist():
            ax, ay = int(a["x"][idx]), int(a["y"][idx])
            if 0 <= ax < w and 0 <= ay < h:
                density[ay, ax] += 1
            phi = 1.0
            lim_sym = s.chem.element_symbols[0] if s.chem.element_symbols else ""
            if "body" in a:
                _, phi, lim = body_status(a["body"][idx], a["body_birth"][idx])
                lim_sym = s.chem.element_symbols[lim]
            aid = int(a["id"][idx])
            agents.append({
                "idx": idx,
                "id": aid,
                "x": ax,
                "y": ay,
                "is_player": bool(a["is_player"][idx]),
                "parent": int(a["parent"][idx]),
                "generation": self.generation_of(aid),
                "energy": float(a["energy"][idx]),
                "health": float(a["health"][idx]),
                "phi": float(phi),
                "limiting": lim_sym,
                "last_action": int(a["last_action"][idx]),
                "last_action_name": ACTION_NAME_BY_ID.get(int(a["last_action"][idx]), "unknown"),
            })
        bio_grid = np.asarray(s.eco.bio, dtype=np.float64).sum(axis=1).reshape(h, w)
        pm = float(getattr(s.eco, "parcel_moles", 0.0) or parcel_moles())
        bio_masses = np.array([float(s.chem.mass(int(cid))) for cid in s.eco.bio_cids], dtype=np.float64)
        bio_slot_kg = np.asarray(s.eco.bio, dtype=np.float64) * bio_masses[None, :] * (pm / 1000.0)
        bio_kg_grid = bio_slot_kg.sum(axis=1).reshape(h, w)
        slot_totals = bio_slot_kg.sum(axis=0)
        tot_kg = float(slot_totals.sum())
        dom_tissue: dict[int, float] = {}
        if tot_kg > 0.0:
            for slot, cid_raw in enumerate(s.eco.bio_cids):
                sk = float(slot_totals[slot])
                if sk > 0.0:
                    cid = int(cid_raw)
                    dom_tissue[cid] = dom_tissue.get(cid, 0.0) + sk / tot_kg
        elif len(s.eco.bio_cids) > 0:
            dom_tissue[int(s.eco.bio_cids[0])] = 1.0
        clk = self._solar_clock()
        sol_opt = self._solar_optics(clk)
        prod_rgb = optics.producer_rgb(dom_tissue, chem=s.chem, T_eff_K=float(sol_opt["T_eff_K"]))
        t_range = self._planet_T_range()
        return {
            "schema": "thermobox.overworld.v1",
            "tick": int(s.tick),
            "hour": clk["hour"],
            "day": clk["day"],
            "season_phase": clk["season_phase"],
            "sun_dir": clk["sun_dir"],
            "star": {"T_eff_K": sol_opt["T_eff_K"]},
            "sun_rgb": sol_opt["sun_rgb"],
            "sky_rgb": sol_opt["sky_rgb"],
            "T_range": t_range,
            "world_seed": self.world_seed,
            "chem_hash": self.chem_hash,
            "width": w,
            "height": h,
            "zone_names": list(ZONE_NAMES),
            "biome_names": list(BIOME_NAMES),
            "food_cid": int(s.food_cid),
            "food_formula": compound_formula(s, int(s.food_cid)),
            "element_symbols": _element_symbols(s),
            "terrain": terrain_payload,
            "planet": planet_payload,
            "bio_total": bio_grid.tolist(),
            "bio_kg": bio_kg_grid.tolist(),
            "producer_rgb": [float(c) for c in prod_rgb],
            "agent_density": density.tolist(),
            "agents": agents,
            "block_stats": self._block_stats_summary(),
        }

    def cell_snapshot(self, cx: int, cy: int) -> dict[str, Any]:
        """Extract authoritative simulation state for cell `(cx, cy)` without mutating Sim."""
        s = self.sim
        w, h = int(s.cfg.width), int(s.cfg.height)
        if not (0 <= cx < w and 0 <= cy < h):
            raise ValueError(f"cell ({cx}, {cy}) out of bounds {w}x{h}")
        cell = int(cy) * w + int(cx)
        snap: dict[str, Any] = {
            "x": int(cx),
            "y": int(cy),
            "cell": cell,
            "food_cid": int(s.food_cid),
            "bio": [float(v) for v in s.eco.bio[cell].tolist()],
            "stock": [float(v) for v in s.eco.stock[cell].tolist()],
            "waste": [
                [int(c), float(q)]
                for c, q in zip(s.eco.waste_cid[cell].tolist(), s.eco.waste_qty[cell].tolist())
                if int(c) >= 0 and float(q) > 0
            ],
        }
        geo = self._geo_layer()
        if geo is not None:
            t = geo.terrain
            for key in ("elevation", "river", "roughness", "temperature", "moisture", "temperature_K", "insol", "liquid"):
                if key in t:
                    snap[key] = float(t[key][cy, cx])
            for key in ("water", "coast"):
                if key in t:
                    snap[key] = bool(t[key][cy, cx])
            for key in ("biome", "zone_label"):
                if key in t:
                    snap[key] = int(t[key][cy, cx])
        a = s.a
        alive = np.flatnonzero(a["alive"] & (a["x"] == cx) & (a["y"] == cy))
        snap["agents"] = [
            {
                "idx": int(i),
                "id": int(a["id"][i]),
                "is_player": bool(a["is_player"][i]),
                "generation": self.generation_of(int(a["id"][i])),
                "energy": float(a["energy"][i]),
                "health": float(a["health"][i]),
                "last_action": ACTION_NAME_BY_ID.get(int(a["last_action"][i]), "unknown"),
            }
            for i in alive.tolist()
        ]
        return snap

    def _validate_cell(self, cx: int, cy: int) -> tuple[int, int, int]:
        w, h = int(self.sim.cfg.width), int(self.sim.cfg.height)
        ix, iy = int(cx), int(cy)
        if not (0 <= ix < w and 0 <= iy < h):
            raise ValueError(f"cell ({ix}, {iy}) out of bounds {w}x{h}")
        return ix, iy, iy * w + ix

    def _cell_temp_K(self, cx: int, cy: int) -> float | None:
        ix, iy, cell = self._validate_cell(cx, cy)
        base_T: float | None = None
        if getattr(self.sim, "climate_state", None) is not None:
            base_T = float(self.sim.climate_state.T_air_K[cell])
        else:
            geo = self._geo_layer()
            if geo is not None and "temperature_K" in geo.terrain:
                base_T = float(geo.terrain["temperature_K"][iy, ix])
            else:
                pl = getattr(geo, "planet", None) if geo is not None else None
                t_ref = pl.get("T_ref_K") if isinstance(pl, dict) else None
                cell_t = self.sim.cell_temperature(np.array([cell], dtype=np.int64))
                if t_ref is not None and cell_t is not None and len(cell_t) > 0:
                    base_T = float(t_ref) * float(cell_t[0])
                elif isinstance(pl, dict) and pl.get("mean_T_K") is not None:
                    base_T = float(pl["mean_T_K"])
        if base_T is None:
            return None
        offset = float(self.cell_temp_offsets.get((ix, iy), 0.0))
        return float(max(1.0, base_T + offset))

    def _sync_catalog_cids(self) -> list[int]:
        """Collect world-active compound ids without triggering `exergy_value` transient churn."""
        s = self.sim
        n_c = int(getattr(s.chem, "n_compounds", 0))
        cids = self._catalog_cids
        cids.add(int(s.food_cid))
        for r in getattr(s, "reactions", ()):
            for c, q in r.consumes.items():
                if int(q) > 0 and 0 <= int(c) < n_c:
                    cids.add(int(c))
            for c, q in r.produces.items():
                if int(q) > 0 and 0 <= int(c) < n_c:
                    cids.add(int(c))
        for arr in (s.eco.bio_cids, s.eco.waste_cid, s.a["inv_cid"]):
            vals = np.asarray(arr)
            for v in np.unique(vals[vals >= 0]).tolist():
                if 0 <= int(v) < n_c:
                    cids.add(int(v))
        ml = _find_matter_layer(s)
        if ml is not None:
            vals = np.asarray(ml.cm_cid)
            for v in np.unique(vals[vals >= 0]).tolist():
                if 0 <= int(v) < n_c:
                    cids.add(int(v))
        return sorted(c for c in cids if 0 <= int(c) < n_c)

    def _compound_summary_cached(self, cid: int) -> dict[str, Any]:
        c = int(cid)
        cached = self._compound_summary_cache.get(c)
        if cached is None:
            cached = compound_summary(self.sim, c)
            self._compound_summary_cache[c] = cached
        return cached

    def _matter_deposits_at(self, cell: int) -> list[dict[str, Any]]:
        ml = _find_matter_layer(self.sim)
        if ml is None:
            return []
        deposits: list[dict[str, Any]] = []
        cids_row = ml.cm_cid[cell]
        qtys_row = ml.cm_qty[cell]
        for slot in range(len(cids_row)):
            cid = int(cids_row[slot])
            qty = float(qtys_row[slot])
            if cid >= 0 and qty > 0.0:
                summ = self._compound_summary_cached(cid)
                deposits.append({
                    "cid": cid,
                    "formula": summ["formula"],
                    "qty": qty,
                    "roles": dict(summ["roles"]),
                    "dominant_role": summ["dominant_role"],
                })
        return deposits

    def _matter_mults_at(self, cell: int) -> dict[str, float]:
        ml = _find_matter_layer(self.sim)
        if ml is None:
            return {"move": 1.0, "store": 1.0, "defend": 1.0, "react": 1.0}
        cids_row = ml.cm_cid[cell]
        qtys_row = ml.cm_qty[cell]
        active_props = []
        active_qtys = []
        for slot in range(len(cids_row)):
            cid = int(cids_row[slot])
            qty = float(qtys_row[slot])
            if cid >= 0 and qty > 0.0:
                active_props.append(np.asarray(self.sim.chem.properties(cid), dtype=np.float32))
                active_qtys.append(qty)
        if not active_qtys:
            return {"move": 1.0, "store": 1.0, "defend": 1.0, "react": 1.0}
        props_mat = np.stack(active_props, axis=0)
        amounts = np.asarray(active_qtys, dtype=np.float32)
        eff = matter_effects.effect(props_mat, amounts, action="all")
        return {
            "move": float(eff["move"]),
            "store": float(eff["store"]),
            "defend": float(eff["defend"]),
            "react": float(eff["react"]),
        }

    def compounds_catalog(self) -> dict[str, Any]:
        """Export full compound & reaction catalog from `Sim.chem` and `matter_effects`."""
        active_cids = self._sync_catalog_cids()
        return {
            "compounds": [self._compound_summary_cached(c) for c in active_cids],
            "reactions": [reaction_summary(self.sim, rid, r) for rid, r in enumerate(getattr(self.sim, "reactions", ()))],
            "element_symbols": _element_symbols(self.sim),
        }

    def chunk_snapshot(self, cx: int, cy: int, grid_size: int = 16, apply_deltas: bool = True) -> dict[str, Any]:
        """Reconstruct a deterministic local JRPG scene chunk for `(cx, cy)`."""
        ix, iy, cell = self._validate_cell(cx, cy)
        deltas = self.delta_journal.get((ix, iy), []) if apply_deltas else ()
        chunk = reconstruct_chunk(
            self.world_seed, self.chem_hash, ix, iy,
            self.cell_snapshot(ix, iy), deltas=deltas, grid_size=grid_size,
        )
        deposits = self._matter_deposits_at(cell)
        cids = {int(self.sim.food_cid)}
        for prop in chunk["props"]:
            if "cid" in prop and int(prop["cid"]) >= 0:
                cids.add(int(prop["cid"]))
        for dep in deposits:
            cids.add(int(dep["cid"]))
        syms = _element_symbols(self.sim)
        active_cids = sorted(set(self._sync_catalog_cids()) | cids)
        chunk["formulas"] = {str(c): compound_formula(self.sim, c) for c in sorted(cids)}
        chunk["cell_temp_K"] = self._cell_temp_K(ix, iy)
        chunk["element_stock"] = {
            syms[e]: float(self.sim.eco.stock[cell, e]) for e in range(len(syms))
        }
        chunk["matter_deposits"] = deposits
        chunk["matter_mults"] = self._matter_mults_at(cell)
        chunk["compounds"] = {str(c): self._compound_summary_cached(c) for c in active_cids}
        chunk["food_cid"] = int(self.sim.food_cid)
        return chunk

    def record_chunk_delta(self, cx: int, cy: int, delta: dict[str, Any]) -> dict[str, Any]:
        """Append a visual/local interaction delta to chunk `(cx, cy)` journal and return updated chunk."""
        key = (int(cx), int(cy))
        self.delta_journal.setdefault(key, []).append(dict(delta))
        return self.chunk_snapshot(key[0], key[1], apply_deltas=True)

    def clear_chunk_deltas(self, cx: int, cy: int) -> None:
        self.delta_journal.pop((int(cx), int(cy)), None)

    def _record_creative_delta(self, cid: int, signed_qty: float) -> None:
        if abs(float(signed_qty)) <= 0.0:
            return
        bsim = _ensure_bridge_sim(self.sim)
        n_e = int(bsim.cfg.n_elements)
        bsim.eco._ensure_atom_counts()
        c_atoms = getattr(bsim, "_bridge_creative_atoms", None)
        if c_atoms is None or len(c_atoms) < n_e:
            prev = np.zeros(n_e, dtype=np.float64)
            if c_atoms is not None:
                prev[:min(len(c_atoms), n_e)] = np.asarray(c_atoms, dtype=np.float64)[:n_e]
            c_atoms = prev
        atoms, _ = bsim.chem.graph(int(cid))
        delta_counts = np.bincount(np.asarray(atoms, dtype=np.int64), minlength=n_e)[:n_e]
        c_atoms += float(signed_qty) * delta_counts.astype(np.float64)
        bsim._bridge_creative_atoms = c_atoms
        bsim._bridge_creative_H = float(getattr(bsim, "_bridge_creative_H", 0.0)) + (
            float(signed_qty) * float(bsim.chem.formation_energy(int(cid)))
        )

    def _active_player_idx(self, required: bool = False) -> int | None:
        pidx = getattr(self.sim, "player", None)
        if pidx is not None and bool(self.sim.a["alive"][int(pidx)]):
            return int(pidx)
        if required:
            raise ValueError("no alive active player")
        return None

    def _validate_cid(self, cid: int) -> int:
        c = int(cid)
        n_c = int(getattr(self.sim.chem, "n_compounds", 0))
        if c < 0 or c >= n_c:
            raise ValueError(f"invalid cid {c} (valid 0..{n_c - 1})")
        return c

    def _store_product_qty(self, cell: int, pidx: int | None, cid: int, qty: float, prefer_matter: bool) -> None:
        """Store `qty` moles cleanly into target container, spilling overflow without atom loss."""
        rem = float(qty)
        if rem <= 1e-12:
            return
        ml = _find_matter_layer(self.sim)
        if prefer_matter and ml is not None:
            dep = float(ml.deposit(cell, cid, rem))
            rem = max(0.0, rem - dep)
        if rem > 1e-12 and pidx is not None:
            added = float(inv.add(self.sim.a, pidx, cid, rem))
            rem = max(0.0, rem - added)
        if rem > 1e-12 and ml is not None and not prefer_matter:
            dep = float(ml.deposit(cell, cid, rem))
            rem = max(0.0, rem - dep)
        if rem > 1e-12:
            self.sim.eco.emit(cell, cid, rem)

    def matter_deposit(self, cx: int, cy: int, cid: int, qty: float, creative: bool = False) -> dict[str, Any]:
        """Deposit `qty` moles of compound `cid` at `(cx, cy)` into `MatterLayer` or `delta_journal`."""
        ix, iy, cell = self._validate_cell(cx, cy)
        c = self._validate_cid(cid)
        req = float(qty)
        if not math.isfinite(req) or req <= 0.0:
            raise ValueError(f"qty must be positive finite, got {qty!r}")

        pidx = self._active_player_idx(required=not creative)
        ml = _find_matter_layer(self.sim)
        reason = "ok"
        deposited = 0.0

        if creative:
            req_f32 = float(np.float32(req))
            if ml is not None:
                deposited = float(ml.deposit(cell, c, req_f32))
                if deposited > 0.0:
                    self._record_creative_delta(c, deposited)
                else:
                    reason = "matter_slots_full"
            else:
                self.delta_journal.setdefault((ix, iy), []).append(
                    {"op": "drop_item", "cid": c, "qty": req_f32}
                )
                deposited = req_f32
        else:
            assert pidx is not None
            avail = float(inv.total_qty(self.sim.a, pidx, c))
            take_req = float(np.float32(min(req, avail)))
            if take_req <= 1e-12:
                reason = "insufficient_inventory"
            else:
                taken = float(inv.remove(self.sim.a, pidx, c, take_req))
                if taken <= 1e-12:
                    reason = "insufficient_inventory"
                elif ml is not None:
                    deposited = float(ml.deposit(cell, c, taken))
                    leftover = taken - deposited
                    if leftover > 1e-12:
                        # Refund any unaccepted overflow (e.g. 4 MatterLayer slots occupied)
                        readded = float(inv.add(self.sim.a, pidx, c, leftover))
                        rem = leftover - readded
                        if rem > 1e-12:
                            self.sim.eco.emit(cell, c, rem)
                    if deposited <= 1e-12:
                        reason = "matter_slots_full"
                else:
                    bsim = _ensure_bridge_sim(self.sim)
                    escrow = getattr(bsim, "_bridge_journal_escrow", {})
                    escrow[c] = float(escrow.get(c, 0.0)) + taken
                    bsim._bridge_journal_escrow = escrow
                    self.delta_journal.setdefault((ix, iy), []).append(
                        {"op": "drop_item", "cid": c, "qty": taken}
                    )
                    deposited = taken

        return {
            "cid": c,
            "formula": compound_formula(self.sim, c),
            "coords": [ix, iy],
            "deposited_qty": float(deposited),
            "creative": bool(creative),
            "reason": reason,
            "player": self.player_state() if self.sim.player is not None else None,
            "chunk": self.chunk_snapshot(ix, iy),
        }

    def matter_pickup(self, cx: int, cy: int, cid: int, qty: float, creative: bool = False) -> dict[str, Any]:
        """Pick up/harvest `qty` moles of `cid` at `(cx, cy)` into player inventory."""
        ix, iy, cell = self._validate_cell(cx, cy)
        c = self._validate_cid(cid)
        req = float(qty)
        if not math.isfinite(req) or req <= 0.0:
            raise ValueError(f"qty must be positive finite, got {qty!r}")

        pidx = self._active_player_idx(required=True)
        assert pidx is not None
        picked = 0.0
        sources: list[str] = []
        reason = "ok"

        if creative:
            req_f32 = float(np.float32(req))
            added = float(inv.add(self.sim.a, pidx, c, req_f32))
            if added > 0.0:
                self._record_creative_delta(c, added)
                picked = added
                sources.append("creative")
            else:
                reason = "inventory_full"
        else:
            need = float(np.float32(req))
            ml = _find_matter_layer(self.sim)
            if ml is not None and need > 1e-12:
                from_ml = float(ml.pickup(cell, c, need))
                if from_ml > 1e-12:
                    added = float(inv.add(self.sim.a, pidx, c, from_ml))
                    if from_ml - added > 1e-12:
                        ml.deposit(cell, c, from_ml - added)
                    if added > 1e-12:
                        picked += added
                        need = max(0.0, need - added)
                        sources.append("matter_layer")

            # Check recorded delta_journal drops matching `c`
            if need > 1e-12 and (ix, iy) in self.delta_journal:
                cur_chunk = reconstruct_chunk(
                    self.world_seed, self.chem_hash, ix, iy,
                    self.cell_snapshot(ix, iy), deltas=self.delta_journal[(ix, iy)],
                )
                for prop in cur_chunk["props"]:
                    if need <= 1e-12:
                        break
                    if prop.get("kind") == "player_drop" and int(prop.get("cid", -1)) == c:
                        avail_drop = float(prop.get("qty", 0.0))
                        want_d = float(np.float32(min(need, avail_drop)))
                        if want_d > 1e-12:
                            added = float(inv.add(self.sim.a, pidx, c, want_d))
                            if added > 1e-12:
                                self.delta_journal[(ix, iy)].append(
                                    {"op": "take_drop", "prop_id": prop["prop_id"], "qty": added}
                                )
                                bsim = _ensure_bridge_sim(self.sim)
                                escrow = getattr(bsim, "_bridge_journal_escrow", {})
                                escrow[c] = max(0.0, float(escrow.get(c, 0.0)) - added)
                                bsim._bridge_journal_escrow = escrow
                                picked += added
                                need = max(0.0, need - added)
                                if "drops" not in sources:
                                    sources.append("drops")

            # Check eco.waste slots at `cell`
            if need > 1e-12:
                w_cids = self.sim.eco.waste_cid[cell]
                w_qtys = self.sim.eco.waste_qty[cell]
                for slot in range(len(w_cids)):
                    if need <= 1e-12:
                        break
                    if int(w_cids[slot]) == c and float(w_qtys[slot]) > 1e-12:
                        want_w = float(np.float32(min(need, float(w_qtys[slot]))))
                        added = float(inv.add(self.sim.a, pidx, c, want_w))
                        if added > 1e-12:
                            rem_w = float(w_qtys[slot]) - added
                            if rem_w <= 1e-9:
                                w_cids[slot] = -1
                                w_qtys[slot] = 0.0
                            else:
                                w_qtys[slot] = rem_w
                            picked += added
                            need = max(0.0, need - added)
                            if "drops" not in sources:
                                sources.append("drops")

            # Elemental mineral harvest from `eco.stock` when matching single-element compound
            if need > 1e-12:
                atoms, _ = self.sim.chem.graph(c)
                if atoms and len(set(int(e) for e in atoms)) == 1:
                    elem = int(atoms[0])
                    per_mol = float(len(atoms))
                    stock_mol = float(self.sim.eco.stock[cell, elem]) / per_mol
                    want_s = float(np.float32(min(need, stock_mol)))
                    if want_s > 1e-12:
                        added = float(inv.add(self.sim.a, pidx, c, want_s))
                        if added > 1e-12:
                            harvested_elem = float(self.sim.eco.harvest(cell, elem, added * per_mol))
                            actual_mol = harvested_elem / per_mol
                            if added - actual_mol > 1e-9:
                                inv.remove(self.sim.a, pidx, c, added - actual_mol)
                            if actual_mol > 1e-12:
                                bsim = _ensure_bridge_sim(self.sim)
                                bsim._bridge_mineral_H = float(getattr(bsim, "_bridge_mineral_H", 0.0)) + (
                                    actual_mol * float(bsim.chem.formation_energy(c))
                                )
                                picked += actual_mol
                                need = max(0.0, need - actual_mol)
                                sources.append("eco_stock")

            if picked <= 1e-12:
                has_free_slot = bool(np.any(self.sim.a["inv_cid"][pidx] < 0) or np.any(self.sim.a["inv_cid"][pidx] == c))
                reason = "inventory_full" if not has_free_slot else "none_available"

        return {
            "cid": c,
            "formula": compound_formula(self.sim, c),
            "coords": [ix, iy],
            "picked_qty": float(picked),
            "creative": bool(creative),
            "source": ",".join(sources) if sources else "none",
            "reason": reason,
            "player": self.player_state(),
            "chunk": self.chunk_snapshot(ix, iy),
        }

    def _find_or_discover_reactions(
        self, ix: int, iy: int, cell: int, cid_a: int, cid_b: int, creative: bool
    ) -> list[tuple[Reaction, bool]]:
        """Collect candidate reactions from `sim.reactions` or genuine `sim.chem` discovery."""
        seen: set[tuple[tuple[tuple[int, int], ...], tuple[tuple[int, int], ...]]] = set()
        results: list[tuple[Reaction, bool]] = []

        def _rxn_matches(rxn: Reaction) -> bool:
            c_map = {int(k): int(v) for k, v in rxn.consumes.items() if int(v) > 0}
            if cid_a not in c_map:
                return False
            if cid_b >= 0:
                if cid_a == cid_b:
                    return c_map.get(cid_a, 0) >= 2
                return cid_b in c_map
            return True

        def _add(rxn: Reaction, discovered: bool) -> None:
            if not _rxn_matches(rxn):
                return
            sig = (
                tuple(sorted((int(k), int(v)) for k, v in rxn.consumes.items() if int(v) > 0)),
                tuple(sorted((int(k), int(v)) for k, v in rxn.produces.items() if int(v) > 0)),
            )
            if sig not in seen:
                seen.add(sig)
                results.append((rxn, discovered))

        for rxn in getattr(self.sim, "reactions", ()):
            _add(rxn, False)

        if results:
            return results

        # Genuine discovery via `Sim.chem` using an isolated deterministic RNG (never perturbs `sim.rng`)
        rng = np.random.default_rng(
            mix_seed(self.world_seed, "voxel_react", int(self.sim.tick), ix, iy, cid_a, cid_b)
        )
        chem = self.sim.chem
        if cid_b >= 0:
            for rxn in chem.exchange_reactions(cid_a, cid_b):
                _add(rxn, True)
            for rxn in chem.contact_routes(cid_a, ox=cid_b):
                _add(rxn, True)
            if cid_a != cid_b:
                for rxn in chem.contact_routes(cid_b, ox=cid_a):
                    _add(rxn, True)
            if not results:
                for rxn in chem.candidate_reactions([cid_a, cid_b], rng, join_trials=12, exchange=True):
                    _add(rxn, True)
        else:
            for rxn in chem.candidate_reactions([cid_a], rng, join_trials=12, exchange=True):
                _add(rxn, True)
            for rxn in chem.exchange_reactions(cid_a, cid_a):
                _add(rxn, True)
            for rxn in chem.contact_routes(cid_a):
                _add(rxn, True)
        return results

    def voxel_react(
        self,
        cx: int,
        cy: int,
        cid_a: int,
        cid_b: int = -1,
        temp_K: float = 290.0,
        creative: bool = False,
    ) -> dict[str, Any]:
        """Attempt thermal/catalytic voxel reaction via `Sim.chem` with exact conservation."""
        ix, iy, cell = self._validate_cell(cx, cy)
        ca = self._validate_cid(cid_a)
        cb = -1 if int(cid_b) < 0 else self._validate_cid(int(cid_b))
        T_k = float(temp_K)
        if not math.isfinite(T_k) or T_k <= 0.0:
            raise ValueError(f"temp_K must be positive finite, got {temp_K!r}")

        pidx = self._active_player_idx(required=False)
        prev_n_compounds = int(getattr(self.sim.chem, "n_compounds", 0))
        candidates = self._find_or_discover_reactions(ix, iy, cell, ca, cb, bool(creative))

        def _fail_payload(reason: str, threshold_k: float | None = None) -> dict[str, Any]:
            return {
                "fired": False,
                "reason": reason,
                "coords": [ix, iy],
                "temp_K": T_k,
                "threshold_K": threshold_k,
                "cell_temp_K": self._cell_temp_K(ix, iy),
                "consumes": {},
                "produces": {},
                "delta_H": 0.0,
                "heat_K": 0.0,
                "formula_eq": "",
                "discovered_cids": [],
                "player": self.player_state() if self.sim.player is not None else None,
                "chunk": self.chunk_snapshot(ix, iy),
            }

        if not candidates:
            return _fail_payload("no_matching_reaction")

        ml = _find_matter_layer(self.sim)

        def _avail_for(rcid: int) -> float:
            tot = 0.0
            if ml is not None:
                tot += float(ml.cm_qty[cell][ml.cm_cid[cell] == rcid].sum())
            if pidx is not None:
                tot += float(inv.total_qty(self.sim.a, pidx, rcid))
            return tot

        def _best_catalyst(rxn: Reaction) -> int | None:
            cats = getattr(rxn, "catalysts", ())
            if not cats:
                return None
            for cat in cats:
                if _avail_for(int(cat)) > 1e-9:
                    return int(cat)
            return int(cats[0]) if creative else None

        scored: list[tuple[tuple[int, int, int, float, float], Reaction, bool, int | None, float, bool]] = []
        for rxn, is_disc in candidates:
            cat = _best_catalyst(rxn)
            thr = _reaction_threshold_K(self.sim, rxn, catalyst=cat)
            c_map = {int(k): int(v) for k, v in rxn.consumes.items() if int(v) > 0}
            unary_pref = 0 if (cb < 0 and len(c_map) == 1) else 1
            has_mat = True if creative else all(_avail_for(rc) >= float(rq) - 1e-7 for rc, rq in c_map.items())
            under_temp = 0 if T_k >= thr else 1
            dH = _reaction_delta_H(self.sim, rxn)
            key = (0 if has_mat else 1, unary_pref, under_temp, thr, dH)
            scored.append((key, rxn, is_disc, cat, thr, has_mat))
        scored.sort(key=lambda item: item[0])

        _, chosen, is_disc, cat, thr, has_mat = scored[0]
        if T_k < thr:
            return _fail_payload(f"below_threshold_K ({T_k:.2f}K < {thr:.2f}K)", threshold_k=thr)
        if not has_mat:
            missing = [
                compound_formula(self.sim, int(rc))
                for rc, rq in chosen.consumes.items()
                if int(rq) > 0 and _avail_for(int(rc)) < float(rq) - 1e-7
            ]
            return _fail_payload(f"insufficient_reactants: {', '.join(missing)}", threshold_k=thr)

        # Draw reactants cleanly (only when not creative) with full rollback guard
        drawn_ml: list[tuple[int, float]] = []
        drawn_inv: list[tuple[int, float]] = []
        reactant_counts = {int(k): int(v) for k, v in chosen.consumes.items() if int(v) > 0}

        if not creative:
            for rcid, rqty in reactant_counts.items():
                need = float(rqty)
                if ml is not None and need > 1e-12:
                    t_ml = float(ml.pickup(cell, rcid, need))
                    if t_ml > 0.0:
                        drawn_ml.append((rcid, t_ml))
                        need = max(0.0, need - t_ml)
                if pidx is not None and need > 1e-12:
                    t_inv = float(inv.remove(self.sim.a, pidx, rcid, need))
                    if t_inv > 0.0:
                        drawn_inv.append((rcid, t_inv))
                        need = max(0.0, need - t_inv)

        energy_in = max(float(chosen.barrier) * 1.1 + 1.0, float(chosen.dG) + 1.0, 1.0)
        res = self.sim.chem.react(reactant_counts, chosen, energy_in, catalyst=cat, T=None)
        if not res.ok:
            # Rollback any drawn reactants cleanly
            for rcid, amt in drawn_ml:
                if ml is not None:
                    ml.deposit(cell, rcid, amt)
            for rcid, amt in drawn_inv:
                if pidx is not None:
                    inv.add(self.sim.a, pidx, rcid, amt)
            return _fail_payload("reaction_rejected_by_chem", threshold_k=thr)

        total_from_ml = sum(q for _, q in drawn_ml)
        total_from_inv = sum(q for _, q in drawn_inv)
        prefer_matter = bool(creative or (ml is not None and total_from_ml >= total_from_inv))

        for pcid, pqty in res.produced.items():
            pc = int(pcid)
            pq = int(pqty)
            if pq > 0:
                self._store_product_qty(cell, pidx, pc, float(pq), prefer_matter=prefer_matter)
                if creative:
                    self._record_creative_delta(pc, float(pq))

        dH = float(
            sum(float(self.sim.chem.formation_energy(int(c))) * int(q) for c, q in res.produced.items())
            - sum(float(self.sim.chem.formation_energy(int(c))) * int(q) for c, q in res.consumed.items())
        )
        heat_released_kJ = -dH
        heat_K = float(round(heat_released_kJ / 6.0, 4))
        if not creative:
            if getattr(self.sim, "thermodynamics", "legacy") == "formation":
                self.sim.energy_heat = float(self.sim.energy_heat) + heat_released_kJ
        self.cell_temp_offsets[(ix, iy)] = float(self.cell_temp_offsets.get((ix, iy), 0.0) + heat_K)

        if is_disc:
            existing_sigs = {
                (
                    tuple(sorted((int(k), int(v)) for k, v in r.consumes.items() if int(v) > 0)),
                    tuple(sorted((int(k), int(v)) for k, v in r.produces.items() if int(v) > 0)),
                )
                for r in getattr(self.sim, "reactions", ())
            }
            new_sig = (
                tuple(sorted((int(k), int(v)) for k, v in chosen.consumes.items() if int(v) > 0)),
                tuple(sorted((int(k), int(v)) for k, v in chosen.produces.items() if int(v) > 0)),
            )
            if new_sig not in existing_sigs and hasattr(self.sim, "reactions"):
                self.sim.reactions.append(chosen)

        known_before = set(self._catalog_cids)
        discovered_cids = sorted(
            {
                int(c)
                for c, q in res.produced.items()
                if int(q) > 0 and int(c) not in known_before
            }
        )
        for c in list(res.consumed.keys()) + list(res.produced.keys()):
            if int(c) >= 0:
                self._catalog_cids.add(int(c))
        catalog = self.compounds_catalog()

        return {
            "fired": True,
            "reason": "ok",
            "coords": [ix, iy],
            "temp_K": T_k,
            "threshold_K": thr,
            "cell_temp_K": self._cell_temp_K(ix, iy),
            "consumes": {str(int(c)): int(q) for c, q in res.consumed.items() if int(q) > 0},
            "produces": {str(int(c)): int(q) for c, q in res.produced.items() if int(q) > 0},
            "delta_H": dH,
            "heat_K": heat_K,
            "formula_eq": _reaction_formula_eq(self.sim, chosen),
            "discovered_cids": discovered_cids,
            "compounds": catalog["compounds"],
            "player": self.player_state() if self.sim.player is not None else None,
            "chunk": self.chunk_snapshot(ix, iy),
        }

    def agent_state(self, agent_idx: int) -> dict[str, Any]:
        idx = int(agent_idx)
        aid = int(self.sim.a["id"][idx])
        out = derive_agent_stats(self.sim, idx, generation=self.generation_of(aid))
        out["label"] = self.agent_label(aid)
        out["parents"] = list(self.lineage_parents.get(aid, ([int(self.sim.a["parent"][idx])] if int(self.sim.a["parent"][idx]) >= 0 else [])))
        out["decision"] = _read_decision_trace(self.sim, idx)
        return out

    def _nearby_targets(self, idx: int) -> list[dict[str, Any]]:
        a = self.sim.a
        px, py = int(a["x"][idx]), int(a["y"][idx])
        alive = np.flatnonzero(a["alive"])
        rows: list[tuple[int, dict[str, Any]]] = []
        syms = list(self.sim.chem.element_symbols[:self.sim.cfg.n_elements])
        for j in alive.tolist():
            if j == idx:
                continue
            dx = abs(int(a["x"][j]) - px)
            dy = abs(int(a["y"][j]) - py)
            dist = dx + dy
            if dist > 4:
                continue
            lim_sym = ""
            if "body" in a:
                _, phi, lim = body_status(a["body"][j], a["body_birth"][j])
                lim_sym = syms[lim] if lim < len(syms) else str(lim)
            else:
                phi = 1.0
            aid = int(a["id"][j])
            rows.append((dist, {
                "idx": int(j),
                "id": aid,
                "x": int(a["x"][j]),
                "y": int(a["y"][j]),
                "dist": dist,
                "generation": self.generation_of(aid),
                "health": float(a["health"][j]),
                "phi": float(phi),
                "limiting": lim_sym,
                "last_action": ACTION_NAME_BY_ID.get(int(a["last_action"][j]), "unknown"),
            }))
        rows.sort(key=lambda item: (item[0], item[1]["id"]))
        return [item[1] for item in rows[:12]]

    def player_state(self) -> dict[str, Any]:
        """Return JSON-safe player view + derived SI / reverse-TRPG stats + active chunk."""
        pv = _json_scalar(self.sim.player_view())
        idx = self.sim.player
        derived = None
        chunk = None
        nearby: list[dict[str, Any]] = []
        if idx is not None and bool(self.sim.a["alive"][idx]):
            derived = self.agent_state(int(idx))
            chunk = self.chunk_snapshot(int(self.sim.a["x"][idx]), int(self.sim.a["y"][idx]))
            nearby = self._nearby_targets(int(idx))
        return {
            "schema": "thermobox.player.v1",
            "tick": int(self.sim.tick),
            "player_idx": int(idx) if idx is not None else None,
            "autopilot": bool(getattr(self.sim, "player_autopilot", False)),
            "food_cid": int(self.sim.food_cid),
            "food_formula": compound_formula(self.sim, int(self.sim.food_cid)),
            "element_symbols": list(self.sim.chem.element_symbols[:self.sim.cfg.n_elements]),
            "world_shape": [int(self.sim.cfg.width), int(self.sim.cfg.height)],
            "lineage_score": int(lineage_score(self.tracker.all_records())),
            "life_record": _json_scalar(self.tracker.current),
            "notes": list(self.notes[-16:]),
            "milestones": _json_scalar(self.milestones[-20:]),
            "nearby_targets": nearby,
            "view": pv,
            "derived": derived,
            "chunk": chunk,
        }

    def submit_action(
        self,
        action_dict: dict[str, Any],
        auto_step: bool = False,
        until_turn: bool = False,
    ) -> dict[str, Any]:
        """Submit normalized action for player (and optionally advance 1 tick or until turn resolves)."""
        if self.sim.player is None or not bool(self.sim.a["alive"][self.sim.player]):
            self.sim.succeed_player()
            self._sync_lineage()
        norm = normalize_action(action_dict)
        self.sim.set_player_action(norm)
        step_summary = None
        if until_turn:
            max_ticks = max(1, int(getattr(self.sim, "decide_period", 1)))
            for _ in range(max_ticks):
                step_summary = self.step(1, _queued_act=norm["act"])
                if getattr(self.sim, "_player_action", None) is None:
                    break
        elif auto_step:
            step_summary = self.step(1, _queued_act=norm["act"])
        return {
            "schema": "thermobox.action_ack.v1",
            "accepted": _json_scalar(norm),
            "step": step_summary,
            "player": self.player_state(),
        }

    def _planet_gravity_m_s2(self) -> float:
        """Return planet surface gravity (m/s^2) from params, mass/radius, or 9.81 fallback."""
        geo = self._geo_layer()
        params = geo.planet.get("params", {}) if (geo is not None and isinstance(geo.planet, dict)) else {}
        if "gravity_m_s2" in params and params["gravity_m_s2"] is not None:
            return float(params["gravity_m_s2"])
        mass = params.get("planet_mass_kg")
        radius = params.get("planet_radius_m")
        if mass is not None and radius is not None and float(radius) > 0.0:
            G_SI = 6.67430e-11  # CODATA 2018
            return float(G_SI * float(mass) / (float(radius) ** 2))
        return 9.81

    def _mineral_element_indices(self) -> list[int]:
        """Indices of rock/mineral-forming elements (valence >= 2 and eneg < 3.0)."""
        n_elem = int(self.sim.cfg.n_elements)
        syms = list(self.sim.chem.element_symbols[:n_elem])
        real_elems = {e["symbol"]: e for e in planet_gen.load_real_elements()["elements"]}
        out: list[int] = []
        for e, sym in enumerate(syms):
            info = real_elems.get(sym)
            if info is not None:
                if int(info.get("valence", 0)) >= 2 and float(info.get("eneg", 4.0)) < 3.0:
                    out.append(e)
            else:
                out.append(e)
        return out

    def _cell_mineral_rgb_grid(self) -> list[list[list[float]]]:
        """Per-cell ground colour seen from orbit: the mass-weighted mean of the
        optical colour (optics.compound_rgb under this star) of the cell's
        mineral stock - the same stock mechanisms_patch splits into rock pieces.
        Cells without mineral stock get the stock-weighted planet mean."""
        s = self.sim
        w, h = int(s.cfg.width), int(s.cfg.height)
        elems = self._mineral_element_indices()
        if not elems:
            return []
        t_eff = self._star_T_eff_K()
        rgb = np.array([optics.compound_rgb(int(e), chem=s.chem, T_eff_K=t_eff) for e in elems], dtype=np.float64)
        elem_mass = np.asarray(s.chem.elem_mass, dtype=np.float64)[elems]
        kg = np.asarray(s.eco.stock, dtype=np.float64)[:, elems] * elem_mass[None, :]
        tot = kg.sum(axis=1)
        mean_all = (kg.sum(axis=0) @ rgb) / max(float(kg.sum()), 1e-30)
        with np.errstate(invalid="ignore", divide="ignore"):
            cell = np.where(tot[:, None] > 0, (kg @ rgb) / np.maximum(tot[:, None], 1e-30), mean_all[None, :])
        return np.round(cell, 4).reshape(h, w, 3).tolist()

    def agents_all(self) -> dict[str, Any]:
        """Fast vectorized snapshot of all living agents with cached body_shape."""
        s = self.sim
        a = s.a
        alive = np.flatnonzero(a["alive"])
        tick = int(s.tick)
        n_alive = int(alive.size)
        if n_alive == 0:
            return {"schema": "thermobox.agents_all.v1", "tick": tick, "agents": []}

        cell_edge = float(getattr(s.eco, "cell_edge_m", 1000.0))
        n_elem = int(s.cfg.n_elements)
        syms = list(s.chem.element_symbols[:n_elem])
        pm = float(getattr(s.eco, "parcel_moles", 0.0) or parcel_moles())

        ids = a["id"][alive].astype(np.int64)
        cxs = a["x"][alive].astype(np.int64)
        cys = a["y"][alive].astype(np.int64)
        parents_arr = a["parent"][alive].astype(np.int64)
        acts = a["last_action"][alive].astype(np.int64)

        tx_arr = getattr(s, "_agent_target_x", None)
        ty_arr = getattr(s, "_agent_target_y", None)
        if tx_arr is not None and ty_arr is not None:
            tcx = tx_arr[alive].astype(np.int64)
            tcy = ty_arr[alive].astype(np.int64)
            tcx = np.where(tcx >= 0, tcx, cxs)
            tcy = np.where(tcy >= 0, tcy, cys)
        else:
            tcx = cxs
            tcy = cys

        # Vectorized deterministic SplitMix-style positions inside each cell
        with np.errstate(over="ignore"):
            aid_u = ids.astype(np.uint64)
            tick_u = np.uint64(tick)
            hx = (aid_u * np.uint64(0x9E3779B97F4A7C15) + tick_u * np.uint64(0xBF58476D1CE4E5B9)) >> np.uint64(16)
            hz = (aid_u * np.uint64(0x94D049BB133111EB) + tick_u * np.uint64(0xD6E8FEB86659FD93)) >> np.uint64(16)
            ux = (hx & np.uint64(0xFFFF)).astype(np.float64) / 65536.0
            uz = (hz & np.uint64(0xFFFF)).astype(np.float64) / 65536.0

            x_m = cxs.astype(np.float64) * cell_edge + (0.15 + 0.70 * ux) * cell_edge
            z_m = cys.astype(np.float64) * cell_edge + (0.15 + 0.70 * uz) * cell_edge

            move_mask = (acts == A_MOVE) & ((tcx != cxs) | (tcy != cys))
            if np.any(move_mask):
                dx = np.clip(tcx[move_mask] - cxs[move_mask], -1, 1).astype(np.float64)
                dz = np.clip(tcy[move_mask] - cys[move_mask], -1, 1).astype(np.float64)
                x_m[move_mask] = np.clip(
                    x_m[move_mask] + 0.40 * cell_edge * dx,
                    cxs[move_mask] * cell_edge + 20.0,
                    (cxs[move_mask] + 1) * cell_edge - 20.0,
                )
                z_m[move_mask] = np.clip(
                    z_m[move_mask] + 0.40 * cell_edge * dz,
                    cys[move_mask] * cell_edge + 20.0,
                    (cys[move_mask] + 1) * cell_edge - 20.0,
                )

            harv_mask = acts == A_HARVEST
            if np.any(harv_mask):
                cx_h = cxs[harv_mask].astype(np.uint64)
                cy_h = cys[harv_mask].astype(np.uint64)
                ws_u = np.uint64(self.world_seed)
                rhx = ((ws_u ^ (cx_h * np.uint64(0x9E3779B97F4A7C15)) ^ (cy_h * np.uint64(0xBF58476D1CE4E5B9))) >> np.uint64(16)) & np.uint64(0xFFFF)
                rhz = ((ws_u ^ (cx_h * np.uint64(0x94D049BB133111EB)) ^ (cy_h * np.uint64(0xD6E8FEB86659FD93))) >> np.uint64(16)) & np.uint64(0xFFFF)
                rx = cxs[harv_mask] * cell_edge + (0.20 + 0.60 * (rhx.astype(np.float64) / 65536.0)) * cell_edge
                rz = cys[harv_mask] * cell_edge + (0.20 + 0.60 * (rhz.astype(np.float64) / 65536.0)) * cell_edge
                x_m[harv_mask] = 0.70 * x_m[harv_mask] + 0.30 * rx
                z_m[harv_mask] = 0.70 * z_m[harv_mask] + 0.30 * rz

            trade_mask = (acts == A_OFFER) | (acts == A_ACCEPT)
            if np.any(trade_mask):
                x_m[trade_mask] = 0.70 * x_m[trade_mask] + 0.30 * ((cxs[trade_mask] + 0.5) * cell_edge)
                z_m[trade_mask] = 0.70 * z_m[trade_mask] + 0.30 * ((cys[trade_mask] + 0.5) * cell_edge)

        has_body = "body" in a
        if has_body:
            b_mat = np.asarray(a["body"][alive, :n_elem], dtype=np.float64)
            bb_mat = np.asarray(a["body_birth"][alive, :n_elem], dtype=np.float64)
            elem_mass = np.asarray(s.body_mass[:n_elem], dtype=np.float64)
            masses_kg = (b_mat @ elem_mass) * (pm / 1000.0)
            ratios = np.where(bb_mat > 0.0, b_mat / np.maximum(bb_mat, 1e-12), np.inf)
            lim_indices = np.argmin(ratios, axis=1)
        else:
            masses_kg = np.ones(n_alive, dtype=np.float64)
            lim_indices = np.zeros(n_alive, dtype=np.int64)

        e_raw = np.asarray(a["energy"][alive], dtype=np.float64)
        e_cap = float(getattr(s, "body_energy_cap", np.inf))
        if np.isfinite(e_cap) and e_cap > 0.0:
            e_fracs = np.clip(e_raw / e_cap, 0.0, 1.0)
        else:
            e_fracs = np.clip(e_raw / max(1.0, float(s.cfg.base_metab) * 80.0), 0.0, 1.0)

        gens = self.generations
        cache = self._agent_shape_cache
        genomes = a["genome"]

        ids_list = ids.tolist()
        cxs_list = cxs.tolist()
        cys_list = cys.tolist()
        xm_list = x_m.tolist()
        zm_list = z_m.tolist()
        acts_list = acts.tolist()
        tcx_list = tcx.tolist()
        tcy_list = tcy.tolist()
        masses_list = masses_kg.tolist()
        parents_list = parents_arr.tolist()
        efrac_list = e_fracs.tolist()
        lim_list = lim_indices.tolist()

        agents_out: list[dict[str, Any]] = []
        for k in range(n_alive):
            aid = ids_list[k]
            mass_kg = masses_list[k]
            cached = cache.get(aid)
            if cached is None or abs(mass_kg - cached[0]) / max(cached[0], 1e-9) > 0.05:
                idx = int(alive[k])
                if has_body:
                    b_elem_kg = {syms[e]: float(b_mat[k, e] * elem_mass[e] * pm / 1000.0) for e in range(n_elem)}
                else:
                    b_elem_kg = {syms[0]: float(mass_kg)} if syms else {"C": float(mass_kg)}
                shape = mechanisms.body_shape(b_elem_kg, genomes[idx])
                cache[aid] = (mass_kg, shape)
            else:
                shape = cached[1]
            pid = parents_list[k]
            parents = list(self.lineage_parents.get(aid, ([pid] if pid >= 0 else [])))
            lim_i = lim_list[k]
            agents_out.append({
                "id": aid,
                "label": self.agent_label(aid),
                "cx": cxs_list[k],
                "cy": cys_list[k],
                "x_m": xm_list[k],
                "z_m": zm_list[k],
                "act": ACTION_NAME_BY_ID.get(acts_list[k], "unknown"),
                "target_cx": tcx_list[k],
                "target_cy": tcy_list[k],
                "mass_kg": mass_kg,
                "gen": gens.get(aid, 0),
                "parents": parents,
                "energy_frac": efrac_list[k],
                "limiting": syms[lim_i] if lim_i < len(syms) else str(lim_i),
                "shape": shape,
            })

        if len(cache) > 2 * n_alive + 256:
            alive_set = set(ids_list)
            for dead_id in [k for k in cache if k not in alive_set]:
                del cache[dead_id]

        return {
            "schema": "thermobox.agents_all.v1",
            "tick": tick,
            "agents": agents_out,
        }

    def events_since(self, since_tick: int = 0) -> dict[str, Any]:
        """Return chronicle events (births, deaths, trades, generation records) from `since_tick`."""
        st = int(since_tick)
        return {
            "schema": "thermobox.events.v1",
            "tick": int(self.sim.tick),
            "since_tick": st,
            "events": [e for e in self.chronicle if int(e["tick"]) >= st],
        }

    def climate_overlay(self) -> dict[str, Any]:
        """Return per-cell climate overlay (precip, wind u/v, T_air_K, q_cloud, active fires)."""
        st = getattr(self.sim, "climate_state", None)
        if st is None:
            return {
                "schema": "thermobox.climate_overlay.v1",
                "enabled": False,
                "tick": int(self.sim.tick),
            }
        from . import climate
        data = climate.climate_overlay(st, st.planet)
        data["schema"] = "thermobox.climate_overlay.v1"
        data["enabled"] = True
        return data

    def mechanisms_patch(self, x0_m: float, z0_m: float, size_m: float) -> dict[str, Any]:
        """Generate deterministic producer & mineral mechanism records for world square [x0_m, x0_m+size_m] x [z0_m, z0_m+size_m]."""
        s = self.sim
        x0 = float(x0_m)
        z0 = float(z0_m)
        sz = float(size_m)
        if sz <= 0.0:
            return {"schema": "thermobox.mechanisms_patch.v1", "x0_m": x0, "z0_m": z0, "size_m": sz, "producers": [], "minerals": []}

        x1 = x0 + sz
        z1 = z0 + sz
        w, h = int(s.cfg.width), int(s.cfg.height)
        cell_edge = float(getattr(s.eco, "cell_edge_m", 1000.0))
        cell_area = cell_edge * cell_edge
        pm = float(getattr(s.eco, "parcel_moles", 0.0) or parcel_moles())
        gravity = self._planet_gravity_m_s2()
        t_eff = self._star_T_eff_K()
        geo = self._geo_layer()
        mineral_elems = self._mineral_element_indices()
        elem_mass = np.asarray(s.chem.elem_mass, dtype=np.float64)

        cx_min = max(0, int(math.floor(x0 / cell_edge)))
        cx_max = min(w - 1, int(math.floor((x1 - 1e-12) / cell_edge)))
        cy_min = max(0, int(math.floor(z0 / cell_edge)))
        cy_max = min(h - 1, int(math.floor((z1 - 1e-12) / cell_edge)))

        producers_out: list[dict[str, Any]] = []
        minerals_out: list[dict[str, Any]] = []
        gc_parts: list[tuple[dict[str, Any], float]] = []
        px_floor = math.floor(x0)
        pz_floor = math.floor(z0)

        for cy in range(cy_min, cy_max + 1):
            oz0 = max(z0, cy * cell_edge)
            oz1 = min(z1, (cy + 1) * cell_edge)
            if oz1 <= oz0:
                continue
            for cx in range(cx_min, cx_max + 1):
                ox0 = max(x0, cx * cell_edge)
                ox1 = min(x1, (cx + 1) * cell_edge)
                if ox1 <= ox0:
                    continue
                overlap_area = (ox1 - ox0) * (oz1 - oz0)
                area_frac = overlap_area / cell_area
                cell = cy * w + cx
                patch_seed = mix_seed("patch", self.world_seed, cx, cy, px_floor, pz_floor)
                light = float(geo.terrain["insol"][cy, cx]) if (geo is not None and "insol" in geo.terrain) else 1.0

                # Producers: cell bio mass (kg) * area_frac -> WBE spectrum + ground_cover aggregate
                tissue_kg: dict[int, float] = {}
                cell_bio_kg = 0.0
                for slot, cid_raw in enumerate(s.eco.bio_cids):
                    qty = float(s.eco.bio[cell, slot])
                    if qty > 0.0:
                        cid = int(cid_raw)
                        slot_kg = qty * float(s.chem.mass(cid)) * (pm / 1000.0)
                        if slot_kg > 0.0:
                            tissue_kg[cid] = tissue_kg.get(cid, 0.0) + slot_kg
                            cell_bio_kg += slot_kg
                if cell_bio_kg > 0.0:
                    patch_bio_kg = cell_bio_kg * area_frac
                    tissue_frac = {cid: m / cell_bio_kg for cid, m in tissue_kg.items()}
                    prods, cell_gc = mechanisms.producer_spectrum(
                        patch_bio_kg,
                        tissue_frac,
                        s.chem.properties,
                        light=light,
                        gravity_m_s2=gravity,
                        seed=patch_seed,
                        cx=cx,
                        cy=cy,
                        chem=s.chem,
                        T_eff_K=t_eff,
                        max_records=300,
                        area_m2=overlap_area,
                    )
                    for rec in prods:
                        u, v = rec["pos_local"]
                        rec["x_m"] = float(ox0 + u * (ox1 - ox0))
                        rec["z_m"] = float(oz0 + v * (oz1 - oz0))
                        rec["cx"] = cx
                        rec["cy"] = cy
                        rec["id"] = f"prod_{cx}_{cy}_{px_floor}_{pz_floor}_{rec['id']}"
                        desc = mechanisms.describe_entity(rec)
                        rec["label_en"] = desc["label_en"]
                        rec["label_ru"] = desc["label_ru"]
                        rec["why"] = desc["why"]
                        producers_out.append(rec)
                    if cell_gc is not None:
                        gc_parts.append((cell_gc, overlap_area))

                # Minerals: mineral elements of eco.stock * area_frac + solid MatterLayer deposits * area_frac
                mineral_kg_by_cid: dict[int, float] = {}
                for e in mineral_elems:
                    q_elem = float(s.eco.stock[cell, e])
                    if q_elem > 0.0:
                        m_kg = q_elem * float(elem_mass[e]) * (pm / 1000.0) * area_frac
                        if m_kg > 1e-12:
                            mineral_kg_by_cid[e] = m_kg
                cell_T = self._cell_temp_K(cx, cy)
                for dep in self._matter_deposits_at(cell):
                    cid = int(dep["cid"])
                    qty = float(dep["qty"])
                    if qty > 0.0 and cell_T is not None and materials.material_properties(s.chem, cid)["melt_K"] > cell_T:
                        m_kg = qty * float(s.chem.mass(cid)) * (pm / 1000.0) * area_frac
                        if m_kg > 1e-12:
                            mineral_kg_by_cid[cid] = mineral_kg_by_cid.get(cid, 0.0) + m_kg
                if mineral_kg_by_cid:
                    mins = mechanisms.mineral_pieces(
                        mineral_kg_by_cid,
                        s.chem.properties,
                        seed=patch_seed,
                        cx=cx,
                        cy=cy,
                        chem=s.chem,
                        T_eff_K=t_eff,
                    )
                    for rec in mins:
                        u, v = rec["pos_local"]
                        rec["x_m"] = float(ox0 + u * (ox1 - ox0))
                        rec["z_m"] = float(oz0 + v * (oz1 - oz0))
                        rec["cx"] = cx
                        rec["cy"] = cy
                        rec["id"] = f"min_{cx}_{cy}_{px_floor}_{pz_floor}_{rec['id']}"
                        desc = mechanisms.describe_entity(rec)
                        rec["label_en"] = desc["label_en"]
                        rec["label_ru"] = desc["label_ru"]
                        rec["why"] = desc["why"]
                        minerals_out.append(rec)

        # observer: enforce per-patch 300-record budget; fold excess into ground_cover
        if len(producers_out) > 300:
            producers_out.sort(key=lambda r: float(r["mass_kg"]), reverse=True)
            excess = producers_out[300:]
            producers_out = producers_out[:300]
            for rec in excess:
                gc_parts.append((
                    {
                        "count_per_m2": 1.0,
                        "mass_kg_m2": float(rec["mass_kg"]),
                        "height_mean_m": float(rec["height_m"]),
                        "height_max_m": float(rec["height_m"]),
                        "stem_radius_m": float(rec["stem_radius_m"]),
                        "crown_radius_m": float(rec["crown_radius_m"]),
                        "color_rgb": list(rec["color_rgb"]),
                    },
                    1.0,
                ))

        out: dict[str, Any] = {
            "schema": "thermobox.mechanisms_patch.v1",
            "x0_m": x0,
            "z0_m": z0,
            "size_m": sz,
            "gravity_m_s2": gravity,
            "producers": producers_out,
            "minerals": minerals_out,
        }
        if gc_parts:
            patch_area = sz * sz
            total_gc_count = sum(float(g["count_per_m2"]) * area_i for g, area_i in gc_parts)
            total_gc_mass = sum(float(g["mass_kg_m2"]) * area_i for g, area_i in gc_parts)
            if total_gc_count > 0.0 and total_gc_mass > 0.0:
                h_mean = sum(float(g["height_mean_m"]) * float(g["count_per_m2"]) * area_i for g, area_i in gc_parts) / total_gc_count
                h_max = max(float(g["height_max_m"]) for g, _ in gc_parts)
                r_stem = sum(float(g["stem_radius_m"]) * float(g["count_per_m2"]) * area_i for g, area_i in gc_parts) / total_gc_count
                r_crown = sum(float(g["crown_radius_m"]) * float(g["count_per_m2"]) * area_i for g, area_i in gc_parts) / total_gc_count
                rgb = [
                    round(
                        sum(float(g["color_rgb"][c]) * float(g["mass_kg_m2"]) * area_i for g, area_i in gc_parts) / total_gc_mass,
                        4,
                    )
                    for c in range(3)
                ]
                out["ground_cover"] = {
                    "count_per_m2": float(total_gc_count / patch_area),
                    "mass_kg_m2": float(total_gc_mass / patch_area),
                    "height_mean_m": float(h_mean),
                    "height_max_m": float(h_max),
                    "stem_radius_m": float(r_stem),
                    "crown_radius_m": float(r_crown),
                    "color_rgb": rgb,
                    "seed": int(mix_seed("gc", self.world_seed, px_floor, pz_floor) & 0x7FFFFFFF),
                }
        return out

    def deposits_snapshot(self) -> dict[str, Any]:
        """Return all non-empty matter deposits across the world in SI units."""
        s = self.sim
        w, _h = int(s.cfg.width), int(s.cfg.height)
        ms = getattr(s, "matter_state", None)
        ml = _find_matter_layer(s)
        if ms is not None:
            cm_cid = np.asarray(ms.cm_cid)
            cm_qty = np.asarray(ms.cm_qty)
            cm_temp = np.asarray(ms.cm_temp)
            cm_coh = np.asarray(ms.cm_cohesion)
            cell_temp = np.asarray(ms.cell_temp)
        elif ml is not None:
            cm_cid = np.asarray(ml.cm_cid)
            cm_qty = np.asarray(ml.cm_qty)
            cm_temp = None
            cm_coh = None
            cell_temp = None
        else:
            return {"schema": "thermobox.deposits.v1", "tick": int(s.tick), "deposits": []}

        pm = float(getattr(s.eco, "parcel_moles", 0.0) or parcel_moles())
        t_eff = self._star_T_eff_K()
        geo = self._geo_layer()
        pl = getattr(geo, "planet", None) if geo is not None else None
        t_ref = float(pl["T_ref_K"]) if isinstance(pl, dict) and pl.get("T_ref_K") is not None else None

        mask = (cm_cid >= 0) & (cm_qty > 0.0)
        cells_idx, slots_idx = np.nonzero(mask)
        records: list[dict[str, Any]] = []
        rgb_cache: dict[int, list[float]] = {}
        mass_cache: dict[int, float] = {}
        temp_cache: dict[tuple[int, int], float | None] = {}

        for cell_raw, slot_raw in zip(cells_idx.tolist(), slots_idx.tolist()):
            cell = int(cell_raw)
            slot = int(slot_raw)
            cid = int(cm_cid[cell, slot])
            qty = float(cm_qty[cell, slot])
            if cid < 0 or qty <= 0.0:
                continue
            cx = cell % w
            cy = cell // w
            if (cx, cy) not in temp_cache:
                temp_cache[(cx, cy)] = self._cell_temp_K(cx, cy)
            cell_T = temp_cache[(cx, cy)]
            if cell_T is None:
                T_K: float | None = None
            elif cm_temp is not None and cell_temp is not None:
                dT_sim = float(cm_temp[cell, slot]) - float(cell_temp[cell])
                scale_K = t_ref if t_ref is not None else cell_T
                T_K = float(max(1.0, cell_T + dT_sim * scale_K))
            else:
                T_K = float(cell_T)

            summ = self._compound_summary_cached(cid)
            if cid not in mass_cache:
                mass_cache[cid] = float(s.chem.mass(cid))
            if cid not in rgb_cache:
                rgb_cache[cid] = [float(c) for c in optics.compound_rgb(cid, chem=s.chem, T_eff_K=t_eff)]

            cohesion = float(cm_coh[cell, slot]) if cm_coh is not None else 0.0
            records.append({
                "cx": cx,
                "cy": cy,
                "cid": cid,
                "formula": str(summ["formula"]),
                "qty_mol": qty * pm,
                "mass_kg": qty * mass_cache[cid] * (pm / 1000.0),
                "T_K": T_K,
                "cohesion": cohesion,
                "density_kg_m3": float(summ["density_kg_m3"]),
                "color_rgb": list(rgb_cache[cid]),
            })
        return {
            "schema": "thermobox.deposits.v1",
            "tick": int(s.tick),
            "deposits": records,
        }

    def ai_lore(self, refresh: bool = False, mode: str = "steward") -> dict[str, Any]:
        """Return neural world score + AI-generated genesis lore / dynamic chapter."""
        geo = self._geo_layer()
        pl = geo.planet if (geo is not None and isinstance(geo.planet, dict)) else {}
        tr = geo.terrain if (geo is not None and isinstance(geo.terrain, dict)) else {}
        n_score = neural_curator.score_world(pl, tr)
        solvent = pl.get("solvent", {}) if isinstance(pl.get("solvent"), dict) else {}
        life = pl.get("life", {}) if isinstance(pl.get("life"), dict) else {}
        world_meta = {
            "seed": int(self.world_seed),
            "star_T_eff_K": self._star_T_eff_K(),
            "mean_T_K": float(pl.get("mean_T_K") or 285.0),
            "solvent": str(solvent.get("formula", solvent.get("name", "H2O"))),
            "life_element": str(life.get("symbol", life.get("element", "C"))),
            "limiting_element": self._dominant_limiting_element(),
        }
        if self._genesis_lore is None or not refresh:
            if self._genesis_lore is None:
                self._genesis_lore = self.ai_director.generate_genesis_lore(world_meta, n_score, mode=mode)
            return dict(self._genesis_lore)
        a = self.sim.a
        alive_idx = np.flatnonzero(a["alive"])
        gens = [self.generation_of(int(a["id"][i])) for i in alive_idx.tolist()]
        telemetry = {
            "alive": int(len(alive_idx)),
            "trades_total": int(getattr(self.sim, "trades_total", 0)),
            "deaths": int(getattr(self.sim, "deaths", 0)),
            "max_generation": max(gens, default=0),
            "limiting_element": world_meta["limiting_element"],
            "mean_energy": float(a["energy"][alive_idx].mean()) if len(alive_idx) else 0.0,
        }
        chapter = self.ai_director.generate_chapter(
            world_meta, n_score, telemetry, self.chronicle[-10:], mode=mode
        )
        if self._genesis_lore is not None and "planet_name" in self._genesis_lore:
            chapter["planet_name"] = self._genesis_lore["planet_name"]
        self._genesis_lore = chapter
        return dict(chapter)

    def bio_grid(self) -> dict[str, Any]:
        """Lightweight 2D biomass grid for incremental Observer terrain updates."""
        s = self.sim
        w, h = int(s.cfg.width), int(s.cfg.height)
        pm = float(getattr(s.eco, "parcel_moles", 0.0) or parcel_moles())
        bio_masses = np.array([float(s.chem.mass(int(cid))) for cid in s.eco.bio_cids], dtype=np.float64)
        bio_slot_kg = np.asarray(s.eco.bio, dtype=np.float64) * bio_masses[None, :] * (pm / 1000.0)
        bio_kg_grid = bio_slot_kg.sum(axis=1).reshape(h, w)
        return {
            "schema": "thermobox.bio_grid.v1",
            "tick": int(s.tick),
            "bio_kg": np.round(bio_kg_grid, 4).tolist(),
        }

    def _record_steward_boundary(
        self,
        delta_mass: float = 0.0,
        delta_atoms: np.ndarray | None = None,
        delta_energy: float = 0.0,
    ) -> None:
        s = self.sim
        if delta_mass != 0.0 and hasattr(s, "_mass_initial"):
            s._mass_initial = float(s._mass_initial) + float(delta_mass)
        if delta_atoms is not None and hasattr(s, "body_boundary"):
            n_e = int(s.cfg.n_elements)
            s.body_boundary = np.asarray(s.body_boundary, dtype=np.float64) + np.asarray(delta_atoms, dtype=np.float64)[:n_e]
        if delta_energy != 0.0 and hasattr(s, "_energy_boundary"):
            s._energy_boundary = float(s._energy_boundary) + float(delta_energy)

    def steward_action(
        self,
        tool: str,
        x_m: float,
        z_m: float,
        sandbox: bool | None = None,
    ) -> dict[str, Any]:
        """Execute a God-Sim Steward intervention at world coordinates (x_m, z_m)."""
        s = self.sim
        w, h = int(s.cfg.width), int(s.cfg.height)
        cell_edge = float(getattr(s.eco, "cell_edge_m", 1000.0))
        cx = max(0, min(w - 1, int(float(x_m) / max(1.0, cell_edge))))
        cy = max(0, min(h - 1, int(float(z_m) / max(1.0, cell_edge))))
        cell = cy * w + cx
        tool_name = str(tool).strip().lower()
        is_sandbox = self.sandbox_mode if sandbox is None else bool(sandbox)

        costs = {
            "seed_nutrients": 25.0,
            "thermal_pulse": 20.0,
            "spawn_founder": 40.0,
            "reclaim": 0.0,
        }
        if tool_name not in costs:
            raise ValueError(f"unknown steward tool: {tool!r}")

        cost = 0.0 if is_sandbox else costs[tool_name]
        if cost > 0.0 and self.steward_energy + 1e-9 < cost:
            return {
                "applied": False,
                "tool": tool_name,
                "reason": "insufficient_energy",
                "cx": cx,
                "cy": cy,
                "x_m": float(x_m),
                "z_m": float(z_m),
                "steward": self._steward_summary(),
                "status": self.status_summary(),
            }

        geo = self._geo_layer()
        if geo is not None and isinstance(geo.terrain, dict) and "water" in geo.terrain:
            water_grid = geo.terrain["water"]
            if bool(water_grid[cy, cx]):
                return {
                    "applied": False,
                    "tool": tool_name,
                    "reason": "water_cell",
                    "cx": cx,
                    "cy": cy,
                    "x_m": float(x_m),
                    "z_m": float(z_m),
                    "steward": self._steward_summary(),
                    "status": self.status_summary(),
                }

        n_e = int(s.cfg.n_elements)
        elem_mass = np.asarray(s.chem.elem_mass, dtype=np.float64)[:n_e]
        s.eco._ensure_atom_counts()
        atom_counts = s.eco._atom_counts
        H_arr = s._formation_array() if hasattr(s, "_formation_array") else None

        reason = "ok"
        applied = True

        if tool_name == "seed_nutrients":
            add_stock = np.zeros(n_e, dtype=np.float64)
            n_bio_e = min(6, n_e)
            add_stock[:n_bio_e] = 8.0
            s.eco.stock[cell, :n_e] += add_stock
            delta_atoms = add_stock.copy()
            delta_mass = float(add_stock @ elem_mass)
            delta_H = 0.0

            # Also seed producer biomass in slot 0 so flora & grazers respond immediately
            bio_add = 4.0
            s.eco.bio[cell, 0] = float(s.eco.bio[cell, 0]) + bio_add
            bio_cid = int(s.eco.bio_cids[0])
            delta_atoms += bio_add * np.asarray(atom_counts[bio_cid], dtype=np.float64)[:n_e]
            delta_mass += bio_add * float(s.chem.mass(bio_cid))
            if H_arr is not None and 0 <= bio_cid < len(H_arr):
                delta_H += bio_add * float(H_arr[bio_cid])
            self._record_steward_boundary(delta_mass=delta_mass, delta_atoms=delta_atoms, delta_energy=delta_H)

        elif tool_name == "thermal_pulse":
            ms = getattr(s, "matter_state", None)
            if ms is not None and hasattr(ms, "cell_temp"):
                ms.cell_temp[cell] = min(650.0, float(ms.cell_temp[cell]) + 35.0)
            cs = getattr(s, "climate_state", None)
            if cs is not None and hasattr(cs, "T_surf"):
                cs.T_surf[cy, cx] = min(650.0, float(cs.T_surf[cy, cx]) + 35.0)
            if geo is not None and isinstance(geo.terrain, dict) and "temperature_K" in geo.terrain:
                geo.terrain["temperature_K"][cy, cx] = min(650.0, float(geo.terrain["temperature_K"][cy, cx]) + 35.0)
            self.cell_temp_offsets[(cx, cy)] = min(300.0, float(self.cell_temp_offsets.get((cx, cy), 0.0)) + 35.0)

        elif tool_name == "spawn_founder":
            dead_slots = np.flatnonzero(~s.a["alive"])
            if len(dead_slots) == 0:
                return {
                    "applied": False,
                    "tool": tool_name,
                    "reason": "population_cap",
                    "cx": cx,
                    "cy": cy,
                    "x_m": float(x_m),
                    "z_m": float(z_m),
                    "steward": self._steward_summary(),
                    "status": self.status_summary(),
                }
            slot = int(dead_slots[0])
            alive_slots = np.flatnonzero(s.a["alive"])
            new_id = int(s.a["id"].max()) + 1 if s.a["id"].size > 0 else 1
            if len(alive_slots) > 0:
                best_src = int(alive_slots[int(np.argmax(s.a["energy"][alive_slots]))])
                for key, arr in s.a.items():
                    arr[slot] = arr[best_src].copy() if isinstance(arr[best_src], np.ndarray) else arr[best_src]
            else:
                s.a["health"][slot] = 1.0
                s.a["energy"][slot] = 10.0
                if "body_birth" in s.a and "body" in s.a:
                    s.a["body"][slot] = np.maximum(s.a["body_birth"][slot], 0.1)
            s.a["alive"][slot] = True
            s.a["is_player"][slot] = False
            s.a["id"][slot] = new_id
            s.a["parent"][slot] = -1
            s.a["born"][slot] = int(s.tick)
            s.a["x"][slot] = cx
            s.a["y"][slot] = cy
            s.a["age_ticks"][slot] = 0
            s.a["kills"][slot] = 0
            s.a["attacked_by"][slot] = -1
            s.a["inv_cid"][slot] = -1
            s.a["inv_qty"][slot] = 0.0
            s.a["inv_age"][slot] = 0
            if "body_birth" in s.a and "body" in s.a:
                s.a["body"][slot] = s.a["body_birth"][slot].copy()
            s.a["energy"][slot] = max(float(s.a["energy"][slot]), 10.0)
            if hasattr(s, "rng"):
                s.a["genome"][slot] = np.clip(
                    s.a["genome"][slot].astype(np.float64) * (1.0 + s.rng.normal(0.0, 0.04, size=s.a["genome"][slot].shape)),
                    0.1,
                    10.0,
                )

            delta_atoms = s.a["body"][slot][:n_e].astype(np.float64) if "body" in s.a else np.zeros(n_e, dtype=np.float64)
            delta_mass = float(delta_atoms @ elem_mass)
            delta_energy = float(s.a["energy"][slot])
            self._record_steward_boundary(delta_mass=delta_mass, delta_atoms=delta_atoms, delta_energy=delta_energy)
            self._sync_lineage()

        elif tool_name == "reclaim":
            bio_row = s.eco.bio[cell]
            waste_row = s.eco.waste_qty[cell]
            total_avail = float(bio_row.sum() + waste_row.sum())
            if total_avail <= 0.1:
                return {
                    "applied": False,
                    "tool": tool_name,
                    "reason": "nothing_to_reclaim",
                    "cx": cx,
                    "cy": cy,
                    "x_m": float(x_m),
                    "z_m": float(z_m),
                    "steward": self._steward_summary(),
                    "status": self.status_summary(),
                }
            delta_atoms = np.zeros(n_e, dtype=np.float64)
            delta_mass = 0.0
            delta_H = 0.0
            for k in range(len(bio_row)):
                take_b = float(bio_row[k]) * 0.25
                if take_b > 0.0:
                    s.eco.bio[cell, k] -= take_b
                    bcid = int(s.eco.bio_cids[k])
                    delta_atoms -= take_b * np.asarray(atom_counts[bcid], dtype=np.float64)[:n_e]
                    delta_mass -= take_b * float(s.chem.mass(bcid))
                    if H_arr is not None and 0 <= bcid < len(H_arr):
                        delta_H -= take_b * float(H_arr[bcid])
            for k in range(len(waste_row)):
                wcid = int(s.eco.waste_cid[cell, k])
                take_w = float(waste_row[k]) * 0.25
                if wcid >= 0 and take_w > 0.0:
                    s.eco.waste_qty[cell, k] -= take_w
                    delta_atoms -= take_w * np.asarray(atom_counts[wcid], dtype=np.float64)[:n_e]
                    delta_mass -= take_w * float(s.chem.mass(wcid))
                    if H_arr is not None and 0 <= wcid < len(H_arr):
                        delta_H -= take_w * float(H_arr[wcid])
                    if float(s.eco.waste_qty[cell, k]) <= 1e-9:
                        s.eco.waste_cid[cell, k] = -1
                        s.eco.waste_qty[cell, k] = 0.0
            self._record_steward_boundary(delta_mass=delta_mass, delta_atoms=delta_atoms, delta_energy=delta_H)
            if not is_sandbox:
                self.steward_energy = min(self.steward_energy_max, self.steward_energy + 20.0)

        if cost > 0.0 and applied:
            self.steward_energy = max(0.0, self.steward_energy - cost)

        self.chronicle.append({
            "tick": int(s.tick),
            "type": "steward",
            "tool": tool_name,
            "cx": cx,
            "cy": cy,
            "x_m": float(x_m),
            "z_m": float(z_m),
        })
        if len(self.chronicle) > 4096:
            self.chronicle = self.chronicle[-4096:]

        return {
            "applied": applied,
            "tool": tool_name,
            "reason": reason,
            "cx": cx,
            "cy": cy,
            "x_m": float(x_m),
            "z_m": float(z_m),
            "steward": self._steward_summary(),
            "status": self.status_summary(),
        }

    def rpc(self, req: dict[str, Any]) -> dict[str, Any]:
        """Handle a single JSON RPC command from Godot."""
        cmd = str(req.get("cmd", "")).strip().lower()
        if cmd == "ping":
            return {"ok": True, "schema": "thermobox.rpc.v1", "tick": int(self.sim.tick)}
        if cmd == "status":
            return {"ok": True, "data": self.status_summary()}
        if cmd == "step":
            return {"ok": True, "data": self.step(int(req.get("ticks", 1)))}
        if cmd == "overworld":
            return {"ok": True, "data": self.overworld_snapshot()}
        if cmd == "bio_grid":
            return {"ok": True, "data": self.bio_grid()}
        if cmd == "ai_configure":
            return {"ok": True, "data": self.ai_director.configure(req)}
        if cmd == "ai_lore":
            return {"ok": True, "data": self.ai_lore(refresh=bool(req.get("refresh", False)), mode=str(req.get("mode", "steward")))}
        if cmd == "curate_world":
            return {
                "ok": True,
                "data": neural_curator.curate_best_seed(
                    base_seed=int(req.get("base_seed", 1)),
                    n_candidates=int(req.get("n_candidates", 6)),
                    size=str(req.get("size", "small")),
                ),
            }
        if cmd == "steward_action":
            return {
                "ok": True,
                "data": self.steward_action(
                    str(req["tool"]),
                    float(req["x_m"]),
                    float(req["z_m"]),
                    sandbox=req.get("sandbox"),
                ),
            }
        if cmd == "agents_all":
            return {"ok": True, "data": self.agents_all()}
        if cmd == "events_since":
            return {"ok": True, "data": self.events_since(int(req.get("tick", 0)))}
        if cmd == "climate_overlay":
            return {"ok": True, "data": self.climate_overlay()}
        if cmd == "deposits":
            return {"ok": True, "data": self.deposits_snapshot()}
        if cmd == "mechanisms_patch":
            data = self.mechanisms_patch(
                float(req["x0_m"]),
                float(req["z0_m"]),
                float(req["size_m"]),
            )
            if bool(req.get("compact", False)):
                data = _compact_mechanisms_patch(data)
            return {"ok": True, "data": data}
        if cmd == "compounds":
            return {"ok": True, "data": self.compounds_catalog()}
        if cmd == "chunk":
            return {
                "ok": True,
                "data": self.chunk_snapshot(
                    int(req["cx"]), int(req["cy"]),
                    grid_size=int(req.get("grid_size", 16)),
                    apply_deltas=bool(req.get("apply_deltas", True)),
                ),
            }
        if cmd == "delta":
            return {
                "ok": True,
                "data": self.record_chunk_delta(int(req["cx"]), int(req["cy"]), dict(req["delta"])),
            }
        if cmd == "matter_deposit":
            return {
                "ok": True,
                "data": self.matter_deposit(
                    int(req["cx"]),
                    int(req["cy"]),
                    int(req["cid"]),
                    float(req["qty"]),
                    creative=bool(req.get("creative", False)),
                ),
            }
        if cmd == "matter_pickup":
            return {
                "ok": True,
                "data": self.matter_pickup(
                    int(req["cx"]),
                    int(req["cy"]),
                    int(req["cid"]),
                    float(req["qty"]),
                    creative=bool(req.get("creative", False)),
                ),
            }
        if cmd == "voxel_react":
            return {
                "ok": True,
                "data": self.voxel_react(
                    int(req["cx"]),
                    int(req["cy"]),
                    int(req["cid_a"]),
                    cid_b=int(req.get("cid_b", -1)),
                    temp_K=float(req.get("temp_K", 290.0)),
                    creative=bool(req.get("creative", False)),
                ),
            }
        if cmd == "player":
            return {"ok": True, "data": self.player_state()}
        if cmd == "agent":
            return {"ok": True, "data": self.agent_state(int(req["agent_idx"]))}
        if cmd == "action":
            return {
                "ok": True,
                "data": self.submit_action(
                    dict(req["action"]),
                    auto_step=bool(req.get("auto_step", False)),
                    until_turn=bool(req.get("until_turn", False)),
                ),
            }
        if cmd == "autopilot":
            enabled = bool(req.get("enabled", not getattr(self.sim, "player_autopilot", False)))
            self.sim.player_autopilot = enabled
            self._append_note(f"t={self.sim.tick}: Autopilot {'ON' if enabled else 'OFF'}.")
            return {"ok": True, "autopilot": enabled}
        if cmd == "new_world":
            fresh = self.create(
                seed=int(req.get("seed", self.world_seed)),
                size=str(req.get("size", "small")),
                with_player=bool(req.get("with_player", self.sim.player is not None)),
                flags=req.get("flags", self._flags),
            )
            return {"ok": True, "data": self._replace_with(fresh)}
        if cmd == "save":
            saved = self.save(str(req["path"]))
            return {"ok": True, "path": str(saved)}
        if cmd == "load":
            return {"ok": True, "data": self.load_in_place(str(req["path"]))}
        raise ValueError(f"unknown RPC command: {cmd!r}")
