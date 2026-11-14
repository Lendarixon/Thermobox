"""W19 verification: 600-tick comparison of sexes vs no_sexes, conservation, explainability, and lineage labels."""
from __future__ import annotations

import json
import time
from collections import Counter

import numpy as np

from thermobox import genetics
from thermobox.godot_bridge import WorldSession


def run_600(flags: str) -> dict:
    t0 = time.time()
    session = WorldSession.create(seed=1, size="small", with_player=False, flags=flags)
    sim = session.sim
    checkpoints = []
    for k in range(6):
        d = session.rpc({"cmd": "step", "ticks": 100})["data"]
        checkpoints.append({
            "tick": d["tick"],
            "alive": d["alive"],
            "births": d["births"],
            "deaths": d.get("deaths"),
            "energy_err": d["ledger"]["energy_balance_err"],
            "elapsed_s": round(time.time() - t0, 2),
        })

    a = sim.a
    alive_rows = np.flatnonzero(a["alive"])
    pedigree = getattr(sim, "pedigree", {})
    total_births = int(sim.births)

    two_parent_births = 0
    children_count: Counter[int] = Counter()
    for cid, (p1, p2) in pedigree.items():
        if p1 >= 0:
            children_count[int(p1)] += 1
        if p2 >= 0:
            children_count[int(p2)] += 1
        if p1 >= 0 and p2 >= 0:
            two_parent_births += 1

    gens = [session.generation_of(int(a["id"][r])) for r in alive_rows]
    all_gens = [session.generation_of(cid) for cid in pedigree] + [0]
    max_gen_alive = max(gens) if gens else 0
    max_gen_ever = max(all_gens)

    # Children per agent (over all agents ever in sim: initial 100 + total_births, or over living)
    ever_ids = set(int(x) for x in a["id"][alive_rows]) | set(pedigree.keys())
    for p1, p2 in pedigree.values():
        if p1 >= 0:
            ever_ids.add(int(p1))
        if p2 >= 0:
            ever_ids.add(int(p2))
    avg_children_ever = (sum(children_count.values()) / len(ever_ids)) if ever_ids else 0.0
    avg_children_alive = (sum(children_count[int(a["id"][r])] for r in alive_rows) / len(alive_rows)) if len(alive_rows) else 0.0

    # Kinship distribution among pairs of living agents
    kin_dist: Counter[str] = Counter()
    alive_ids = [int(a["id"][r]) for r in alive_rows]
    for idx_i in range(len(alive_ids)):
        id_i = alive_ids[idx_i]
        for idx_j in range(idx_i + 1, len(alive_ids)):
            r_ij = genetics.kin_r(pedigree, id_i, alive_ids[idx_j], depth=3)
            kin_dist[f"{r_ij:.3f}"] += 1

    ledger = d["ledger"]

    # Sample 5 living agents via RPC `agent` (prefer born agents if any, else living)
    born_rows = [int(r) for r in alive_rows if int(a["id"][r]) in pedigree]
    sample_rows = (born_rows[:5] + [int(r) for r in alive_rows if int(r) not in born_rows[:5]])[:5]
    agent_samples = []
    for r in sample_rows:
        aid = int(a["id"][r])
        resp = session.rpc({"cmd": "agent", "id": aid})["data"]
        p1, p2 = pedigree.get(aid, (-1, -1))
        agent_samples.append({
            "id": aid,
            "label": resp.get("label"),
            "parents": resp.get("parents"),
            "parent_labels": [
                session.agent_label(p1) if p1 >= 0 else None,
                session.agent_label(p2) if p2 >= 0 else None,
            ],
            "generation": session.generation_of(aid),
            "decision": resp.get("decision"),
        })

    return {
        "flags": flags,
        "elapsed_s": round(time.time() - t0, 2),
        "checkpoints": checkpoints,
        "final_alive": int(d["alive"]),
        "total_births": total_births,
        "two_parent_births": two_parent_births,
        "two_parent_share": (two_parent_births / total_births) if total_births > 0 else 0.0,
        "avg_children_ever": avg_children_ever,
        "avg_children_alive": avg_children_alive,
        "max_gen_alive": max_gen_alive,
        "max_gen_ever": max_gen_ever,
        "kinship_pairs_dist": dict(sorted(kin_dist.items())),
        "ledger": ledger,
        "agent_samples": agent_samples,
    }


def main():
    res_sexes = run_600("matter_effects,modifiers,diurnal,sexes")
    res_no_sexes = run_600("matter_effects,modifiers,diurnal,no_sexes")
    out = {"sexes": res_sexes, "no_sexes": res_no_sexes}
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
