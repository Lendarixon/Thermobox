"""Seed sweep for the Thermobox reference world (W6).

Selection by measurement only: every seed runs the *same* laws and the same
feature flags as the Godot bridge (`scripts/godot_server.py` defaults:
`--size small --flags matter_effects,modifiers`), and only the seed varies.
Nothing in this script changes a coefficient, threshold or law; it measures.

Usage:
  venv\\Scripts\\python.exe -B scripts/world_sweep.py --seeds 1-24 --ticks 1500 --procs 6
  venv\\Scripts\\python.exe -B scripts/world_sweep.py --seeds 1-24 --ticks 1500 --procs 6 --out-dir docs/night_1114
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import os
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np

# Exactly the flags `scripts/godot_server.py --flags` defaults to.
SERVER_FLAGS = "matter_effects,modifiers"
SERVER_SIZE = "small"

# Ledger tolerances: the conservation laws themselves, not tuning knobs. A run
# "passes" the ledger gate when the relative mass drift and the largest relative
# element error stay under 1e-6 (float32 ecology stores ~1e-7 relative), and the
# energy balance error stays under 1e-3 of the run's total energy throughput.
MASS_TOL = 1e-6
ELEM_TOL = 1e-6
ENERGY_TOL_REL = 1e-3

FIELDS = [
    "seed", "status", "ticks", "seconds", "ticks_per_s", "error",
    "alive_start", "alive_min", "alive_end", "alive_end_frac_of_cap", "max_agents",
    "births", "deaths", "max_generation", "max_generation_alive", "mean_generation_end",
    "deaths_by_cause", "starve_deaths", "starve_share", "non_famine_deaths",
    "trades", "deficit_reducing_trades", "deficit_reducing_share",
    "distinct_traded_compounds", "top_traded_compounds",
    "cells_occupied_end", "cells_occupied_frac", "mean_agents_per_occupied_cell",
    "ledger_mass_drift_abs", "ledger_elem_rel_err_abs", "ledger_energy_err_abs",
    "ledger_energy_throughput", "ledger_energy_err_rel", "ledger_ok",
    "body_phi_median_end", "body_limiting_end", "mean_energy_end",
]


def _compound_label(sim, cid: int) -> str:
    """Hill formula for `cid` (same rule as the bridge's `compound_formula`)."""
    try:
        from thermobox.godot_bridge import compound_formula
        return compound_formula(sim, int(cid))
    except Exception:
        return f"cid:{cid}"


def run_seed(seed: int, ticks: int, size: str = SERVER_SIZE, flags: str = SERVER_FLAGS) -> dict:
    """Run one seed to completion and return its measured metrics (or the traceback)."""
    row: dict = {"seed": int(seed), "status": "failed", "ticks": 0, "error": ""}
    t0 = time.perf_counter()
    try:
        from thermobox.godot_bridge import WorldSession

        session = WorldSession.create(seed=int(seed), size=size, with_player=True, flags=flags)
        sim = session.sim
        alive_series = [int(np.count_nonzero(sim.a["alive"]))]
        causes: Counter = Counter()
        seen_events = len(sim.events)
        ledger_worst = {"mass": 0.0, "elem": 0.0, "energy": 0.0}
        ledger_throughput = 0.0

        def _ledger() -> dict:
            nonlocal ledger_throughput
            led = sim.ledger()
            ledger_worst["mass"] = max(ledger_worst["mass"], abs(float(led["mass_drift"])))
            errs = led.get("element_relative_error") or [0.0]
            ledger_worst["elem"] = max(ledger_worst["elem"], max(abs(float(x)) for x in errs))
            ledger_worst["energy"] = max(ledger_worst["energy"], abs(float(led["energy_balance_err"])))
            # Total energy that entered the run: the scale the balance error is measured against.
            ledger_throughput = max(ledger_throughput,
                                    abs(float(led.get("energy_in", 0.0))),
                                    abs(float(led.get("energy_stored", 0.0))))
            return led

        for _ in range(int(ticks)):
            sim.step()
            alive_series.append(int(np.count_nonzero(sim.a["alive"])))
            for ev in sim.events[seen_events:]:
                if ev.get("type") == "death":
                    causes[str(ev.get("cause", "unknown"))] += 1
            seen_events = len(sim.events)
            if sim.tick % 50 == 0:
                _ledger()
        led = _ledger()

        a = sim.a
        alive = np.flatnonzero(a["alive"])
        n_alive = int(len(alive))
        cells = np.unique(a["y"][alive].astype(np.int64) * int(sim.cfg.width) + a["x"][alive].astype(np.int64)) if n_alive else np.array([], dtype=np.int64)
        n_cells = int(sim.cfg.width) * int(sim.cfg.height)

        # Trade composition: every committed body trade carries its cids and both
        # partners' *predicted* body-deficit atoms for the incoming compound
        # (`Sim.body_trade_log`, sim.py:2576-2583 / cell_parallel.py:350-354).
        log = list(getattr(sim, "body_trade_log", []))
        traded_cids: Counter = Counter()
        deficit_ok = 0
        for rec in log:
            for cid in rec.get("cids", []):
                traded_cids[int(cid)] += 1
            inc = rec.get("incoming_deficit_atoms") or [0.0, 0.0]
            if len(inc) == 2 and all(float(x) > 0.0 for x in inc):
                deficit_ok += 1

        # Generation is derived from the stored parent id (bridge `_sync_lineage` ->
        # `Session.generations`, id -> generation for every agent ever seen alive);
        # the max over that map is the deepest generation the world reached.
        # `_sync_lineage` only runs while the session is stepped, so sync once more
        # here: otherwise the last ticks' newborns are missing from the map.
        session._sync_lineage()
        max_gen_ever = int(max(session.generations.values(), default=0))
        gens = [int(session.generations.get(int(a["id"][i]), 0)) for i in alive.tolist()]
        # Body status is derived (body_status), not stored: same call the bridge uses.
        from thermobox.body import body_status
        phi_vals, lim_ids = [], []
        for i in alive.tolist():
            try:
                _, phi_i, lim_i = body_status(a["body"][i], a["body_birth"][i])
                phi_vals.append(float(phi_i))
                lim_ids.append(int(lim_i))
            except Exception:
                continue
        phi = np.asarray(phi_vals, dtype=np.float64)
        limiting = np.asarray(lim_ids, dtype=np.int64)
        syms = list(getattr(sim.chem, "element_symbols", []))
        lim_counts = Counter(syms[int(e)] for e in limiting.tolist() if 0 <= int(e) < len(syms))
        n_trades = int(sim.trades_total)
        starve = int(causes.get("starve", 0))
        deaths = int(sim.deaths)
        energy_err = abs(float(led["energy_balance_err"]))
        energy_rel = energy_err / max(1.0, ledger_throughput)
        row.update(
            status="completed",
            ticks=int(sim.tick),
            seconds=round(time.perf_counter() - t0, 3),
            ticks_per_s=round(int(sim.tick) / max(1e-9, time.perf_counter() - t0), 3),
            alive_start=int(alive_series[0]),
            alive_min=int(min(alive_series)),
            alive_end=n_alive,
            alive_end_frac_of_cap=round(n_alive / max(1, int(sim.cfg.max_agents)), 4),
            max_agents=int(sim.cfg.max_agents),
            births=int(sim.births),
            deaths=deaths,
            max_generation=max_gen_ever,
            max_generation_alive=int(max(gens, default=0)),
            mean_generation_end=round(float(np.mean(gens)), 3) if gens else 0.0,
            deaths_by_cause=json.dumps(dict(causes), ensure_ascii=False, sort_keys=True),
            starve_deaths=starve,
            starve_share=round(starve / max(1, deaths), 4),
            non_famine_deaths=int(deaths - starve),
            trades=n_trades,
            deficit_reducing_trades=int(deficit_ok),
            deficit_reducing_share=round(deficit_ok / max(1, n_trades), 4),
            distinct_traded_compounds=int(len(traded_cids)),
            top_traded_compounds=json.dumps(
                [[_compound_label(sim, c), int(n)] for c, n in traded_cids.most_common(5)], ensure_ascii=False),
            cells_occupied_end=int(len(cells)),
            cells_occupied_frac=round(len(cells) / max(1, n_cells), 4),
            mean_agents_per_occupied_cell=round(n_alive / max(1, len(cells)), 3),
            ledger_mass_drift_abs=float(ledger_worst["mass"]),
            ledger_elem_rel_err_abs=float(ledger_worst["elem"]),
            ledger_energy_err_abs=float(ledger_worst["energy"]),
            ledger_energy_throughput=float(ledger_throughput),
            ledger_energy_err_rel=float(energy_rel),
            ledger_ok=bool(ledger_worst["mass"] <= MASS_TOL and ledger_worst["elem"] <= ELEM_TOL
                           and energy_rel <= ENERGY_TOL_REL),
            body_phi_median_end=round(float(np.median(phi)), 4) if phi.size else None,
            body_limiting_end=json.dumps(dict(lim_counts), ensure_ascii=False, sort_keys=True),
            mean_energy_end=round(float(a["energy"][alive].mean()), 3) if n_alive else 0.0,
        )
    except Exception as exc:  # a crashing world is a finding, not a silent skip
        row.update(status="crashed", error=f"{type(exc).__name__}: {exc}",
                   seconds=round(time.perf_counter() - t0, 3),
                   traceback=traceback.format_exc())
    return row


def _worker(payload):
    return run_seed(**payload)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Thermobox reference-world seed sweep (measurement only)")
    p.add_argument("--seeds", default="1-24", help="'1-24' or '1,2,5'")
    p.add_argument("--ticks", type=int, default=1500)
    p.add_argument("--size", default=SERVER_SIZE)
    p.add_argument("--flags", default=SERVER_FLAGS)
    p.add_argument("--procs", type=int, default=6)
    p.add_argument("--out-dir", type=Path, default=_ROOT / "docs" / "night_1114")
    args = p.parse_args(argv)

    if "-" in args.seeds:
        lo, hi = args.seeds.split("-", 1)
        seeds = list(range(int(lo), int(hi) + 1))
    else:
        seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    if args.ticks < 1:
        p.error("--ticks must be positive")

    payloads = [dict(seed=s, ticks=args.ticks, size=args.size, flags=args.flags) for s in seeds]
    started = time.perf_counter()
    rows: list[dict] = []
    procs = max(1, min(int(args.procs), len(seeds)))
    if procs == 1:
        for pl in payloads:
            rows.append(_worker(pl))
            print(f"seed={rows[-1]['seed']} {rows[-1]['status']} alive={rows[-1].get('alive_end')} "
                  f"trades={rows[-1].get('trades')} gen={rows[-1].get('max_generation')}", flush=True)
    else:
        ctx = mp.get_context("spawn")
        with ctx.Pool(processes=procs) as pool:
            for r in pool.imap_unordered(_worker, payloads):
                rows.append(r)
                print(f"seed={r['seed']} {r['status']} alive={r.get('alive_end')} trades={r.get('trades')} "
                      f"gen={r.get('max_generation')} t={r.get('seconds')}s", flush=True)
        rows.sort(key=lambda r: r["seed"])

    args.out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.out_dir / "W6_sweep.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    crashes = [r for r in rows if r["status"] != "completed"]
    crash_path = args.out_dir / "W6_sweep_crashes.txt"
    if crashes:
        crash_path.write_text("\n\n".join(f"seed={r['seed']}\n{r.get('traceback', r.get('error'))}" for r in crashes),
                              encoding="utf-8")
    elif crash_path.exists():
        crash_path.unlink()
    print(f"\n{len(rows)} seeds, {sum(1 for r in rows if r['status'] == 'completed')} completed, "
          f"{len(crashes)} crashed; wall {time.perf_counter() - started:.1f}s; csv -> {csv_path}", flush=True)
    return 0 if not crashes else 1


if __name__ == "__main__":
    raise SystemExit(main())
