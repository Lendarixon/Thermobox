"""Task C2: legacy vs energy decider comparison (honest benchmark, no tuning)."""
import argparse
import json
from pathlib import Path

import numpy as np

ACT_NAMES = ["IDLE", "MOVE", "HARVEST", "REACT", "OFFER", "ACCEPT", "STORE",
             "CONSUME", "INVEST", "EXPLORE", "SEIZE", "IMITATE", "REST",
             "MATE", "TELL"]

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "reports" / "decider_energy"


def run_one(decider, seed, ticks, width=24, height=24, n_agents=300):
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    cfg = WorldConfig(seed=seed, width=width, height=height, n_agents=n_agents)
    cfg.decider = decider
    s = Sim(cfg)
    lo = int(s.a["alive"].sum())
    for _ in range(ticks):
        s.step()
        alive = int(s.a["alive"].sum())
        lo = min(lo, alive)
    causes = {}
    for e in s.events:
        if e.get("type") == "death":
            c = str(e.get("cause", "unspecified"))
            causes[c] = causes.get(c, 0) + 1
    total_act = int(s.action_counts.sum())
    shares = {name: (int(s.action_counts[i]) / total_act if total_act else 0.0)
              for i, name in enumerate(ACT_NAMES)}
    return {
        "alive_end": int(s.a["alive"].sum()),
        "alive_min": lo,
        "births": int(s.births),
        "deaths_total": int(s.deaths),
        "deaths_by_cause": causes,
        "action_shares": shares,
        "action_counts": {name: int(s.action_counts[i])
                          for i, name in enumerate(ACT_NAMES)},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", type=int, default=300)
    a = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    res = {"ticks": a.ticks, "width": 24, "height": 24, "n_agents": 300,
           "runs": {}}
    for decider in ("legacy", "energy"):
        for seed in (1, 2, 3):
            print("run decider=%s seed=%d" % (decider, seed), flush=True)
            res["runs"]["%s/seed%d" % (decider, seed)] = run_one(
                decider, seed, a.ticks)
    (OUT_DIR / ("compare_T%d.json" % a.ticks)).write_text(
        json.dumps(res, indent=2), encoding="utf-8")

    lines = ["# decider comparison: legacy vs energy (%d ticks, 24x24, 300 agents)" % a.ticks,
             "",
             "| decider | seed | alive_end | alive_min | births | deaths | causes |",
             "|---|---|---|---|---|---|---|"]
    for decider in ("legacy", "energy"):
        for seed in (1, 2, 3):
            r = res["runs"]["%s/seed%d" % (decider, seed)]
            causes = ", ".join("%s=%d" % kv for kv in sorted(r["deaths_by_cause"].items()))
            lines.append("| %s | %d | %d | %d | %d | %d | %s |"
                         % (decider, seed, r["alive_end"], r["alive_min"],
                            r["births"], r["deaths_total"], causes or "-"))
    lines += ["", "## action shares (fraction of all decisions)", "",
              "| action | " + " | ".join("legacy/s%d" % s for s in (1, 2, 3))
              + " | " + " | ".join("energy/s%d" % s for s in (1, 2, 3)) + " |",
              "|" + "|".join(["---"] * 7) + "|"]
    for name in ACT_NAMES:
        row = [name]
        for decider in ("legacy", "energy"):
            for seed in (1, 2, 3):
                row.append("%.3f" % res["runs"]["%s/seed%d" % (decider, seed)]["action_shares"][name])
        lines.append("| " + " | ".join(row) + " |")
    lines += ["",
              "_Honest benchmark: no tuning was applied to the energy decider. "
              "Open actions (TELL/IMITATE/MATE/INVEST/EXPLORE) are valued at "
              "minus their true cost, so they are rarely chosen by construction._"]
    (OUT_DIR / ("compare_T%d.md" % a.ticks)).write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:8]))


if __name__ == "__main__":
    main()
