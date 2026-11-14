"""Headless world chronicle, generation tracker, and lightweight SVG exporter.

Usage:
  venv\\Scripts\\python.exe -B scripts/observe.py --seed 1 --size small --ticks 600 --every 200
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from collections import Counter
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np

from thermobox.godot_bridge import WorldSession


_ZONE_PALETTE = [
    "#183a5a",  # ocean
    "#dce8f2",  # ice
    "#8da095",  # tundra
    "#2f5b43",  # taiga
    "#3c7a47",  # temperate_forest
    "#7ca84b",  # grassland
    "#c9ad68",  # desert
    "#a89b44",  # savanna
    "#1b5e34",  # rainforest
    "#47786f",  # wetland
    "#7e7f88",  # alpine
]


def render_overworld_svg(overworld: dict, scale: int = 12) -> str:
    """Render a standalone SVG map of zones, rivers, bio, and agent positions."""
    w = int(overworld["width"])
    h = int(overworld["height"])
    t = overworld.get("terrain", {})
    zones = t.get("zone_label")
    water = t.get("water")
    river = t.get("river")
    bio = overworld.get("bio_total", [])

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * scale}" height="{h * scale}" '
        f'viewBox="0 0 {w * scale} {h * scale}">',
        f'<rect width="100%" height="100%" fill="#0f1722"/>',
    ]
    for y in range(h):
        for x in range(w):
            z = int(zones[y][x]) if zones else 0
            color = _ZONE_PALETTE[z] if 0 <= z < len(_ZONE_PALETTE) else "#444"
            if water and water[y][x]:
                color = _ZONE_PALETTE[0]
            parts.append(f'<rect x="{x * scale}" y="{y * scale}" width="{scale}" height="{scale}" fill="{color}"/>')
            if river and river[y][x] > 0.25 and not (water and water[y][x]):
                parts.append(
                    f'<rect x="{x * scale + scale // 3}" y="{y * scale}" '
                    f'width="{max(2, scale // 3)}" height="{scale}" fill="#4fa4d8" opacity="0.75"/>'
                )
            if bio and bio[y][x] > 0 and not (water and water[y][x]):
                op = min(0.45, 0.08 * np.log1p(bio[y][x]))
                parts.append(
                    f'<rect x="{x * scale}" y="{y * scale}" width="{scale}" height="{scale}" '
                    f'fill="#7ef29d" opacity="{op:.2f}"/>'
                )
    for ag in overworld.get("agents", []):
        cx = int(ag["x"]) * scale + scale // 2
        cy = int(ag["y"]) * scale + scale // 2
        fill = "#ffdd55" if ag.get("is_player") else ("#ff6b6b" if ag.get("generation", 0) > 0 else "#ffffff")
        r = max(2, scale // 3 if ag.get("is_player") else scale // 4)
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>')
    title = html.escape(f"Thermobox t={overworld['tick']} seed={overworld['world_seed']} alive={len(overworld.get('agents', []))}")
    parts.append(f'<text x="6" y="14" fill="#fff" font-family="monospace" font-size="11">{title}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def collect_chronicle(session: WorldSession, ticks: int, every: int) -> dict:
    """Step `session` for `ticks`, recording checkpoints every `every` ticks."""
    snapshots = []
    seen_ev = 0
    while session.sim.tick < ticks:
        target = min(ticks, session.sim.tick + max(1, every))
        death_causes = Counter()
        summary = session.step(target - session.sim.tick)
        for ev in session.sim.events[seen_ev:]:
            if ev.get("type") == "death":
                death_causes[str(ev.get("cause", "unknown"))] += 1
        seen_ev = len(session.sim.events)
        a = session.sim.a
        alive = np.flatnonzero(a["alive"])
        row = dict(summary)
        row["death_causes_window"] = dict(death_causes)
        if "body" in a and len(alive):
            syms = list(session.sim.chem.element_symbols[:session.sim.cfg.n_elements])
            req = [e for e in range(len(syms)) if a["body_birth"][alive[0], e] > 0]
            ratios = a["body"][alive][:, :len(syms)] / np.maximum(a["body_birth"][alive][:, :len(syms)], 1e-30)
            row["mean_body_ratios"] = {syms[e]: round(float(ratios[:, e].mean()), 4) for e in req}
            row["min_ratio_median"] = round(float(np.median(ratios[:, req].min(axis=1))), 4)
        snapshots.append(row)
    return {
        "schema": "thermobox.chronicle.v1",
        "world_seed": session.world_seed,
        "final": snapshots[-1] if snapshots else session.status_summary(),
        "snapshots": snapshots,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Thermobox headless world chronicle and SVG observer")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--size", default="small")
    p.add_argument("--agents", type=int, default=None)
    p.add_argument("--ticks", type=int, default=300)
    p.add_argument("--every", type=int, default=100)
    p.add_argument("--load", type=Path, default=None)
    p.add_argument("--out-json", type=Path, default=None)
    p.add_argument("--out-svg", type=Path, default=None)
    args = p.parse_args(argv)

    session = (
        WorldSession.load(args.load)
        if args.load is not None
        else WorldSession.create(seed=args.seed, size=args.size, agents=args.agents)
    )
    chron = collect_chronicle(session, ticks=args.ticks, every=args.every)
    for row in chron["snapshots"]:
        led = row["ledger"]
        print(
            f"t={row['tick']:4d} alive={row['alive']:3d} births={row['births']:4d} deaths={row['deaths']:4d} "
            f"max_gen={row['max_generation']:2d} trades={row['trades_total']:4d} "
            f"e_mean={row['mean_energy']:6.2f} med_phi={row.get('min_ratio_median', 1.0):.3f} "
            f"err=({led['mass_drift']:.1e}, {led['max_elem_rel_err']:.1e}, {led['energy_balance_err']:.1e})",
            flush=True,
        )
    if args.out_json is not None:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(chron, indent=2), encoding="utf-8")
    if args.out_svg is not None:
        args.out_svg.parent.mkdir(parents=True, exist_ok=True)
        args.out_svg.write_text(render_overworld_svg(session.overworld_snapshot()), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
