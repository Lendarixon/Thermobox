"""Scratch: rank the W6 sweep by the pre-registered criterion. Not a deliverable."""
import csv, json, sys

rows = list(csv.DictReader(open(sys.argv[1] if len(sys.argv) > 1 else
                               "C:/Users/ninja/Desktop/Thermobox/docs/night_1114/W6_sweep.csv", encoding="utf-8")))
f = lambda r, k: float(r[k]) if r.get(k) not in (None, "") else 0.0
gate1 = [r for r in rows if r["status"] == "completed" and r["ledger_ok"] == "True" and int(r["alive_end"]) > 0]
print("gate1 passed", len(gate1), "of", len(rows))
crit = {
    "max_generation": lambda r: f(r, "max_generation"),
    "deficit_reducing_share": lambda r: f(r, "deficit_reducing_share"),
    "cells_occupied_frac": lambda r: f(r, "cells_occupied_frac"),
    "non_famine_deaths": lambda r: f(r, "non_famine_deaths"),
    "alive_end": lambda r: f(r, "alive_end"),
}
import statistics as st
z = {}
for name, fn in crit.items():
    vals = [fn(r) for r in gate1]
    m, s = st.mean(vals), st.pstdev(vals)
    z[name] = [(v - m) / s if s > 0 else 0.0 for v in vals]
    print(f"{name}: mean={m:.4g} sd={s:.4g} min={min(vals):.4g} max={max(vals):.4g}")
scored = []
for i, r in enumerate(gate1):
    score = sum(z[k][i] for k in crit)
    scored.append((score, r))
scored.sort(key=lambda t: -t[0])
print("\nrank seed score gen gen_alive alive cells frac dr_share nonfamine trades births deaths causes")
for rank, (sc, r) in enumerate(scored, 1):
    print(f"{rank:2d} {r['seed']:>3} {sc:+.3f} {r['max_generation']} {r['max_generation_alive']} {r['alive_end']} "
          f"{r['cells_occupied_end']} {r['cells_occupied_frac']} {r['deficit_reducing_share']} {r['non_famine_deaths']} "
          f"{r['trades']} {r['births']} {r['deaths']} {r['deaths_by_cause']}")
