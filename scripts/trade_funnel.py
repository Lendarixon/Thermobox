"""T1 trade funnel: diagnose why barter almost never happens (diagnosis only).

Wraps Market methods inside this script only (no core edits) and counts each
return/failure branch by name. Run: venv python with PYTHONPATH=repo root,
PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_T1.

Funnel per run: decisions choosing OFFER / ACCEPT -> offers posted ->
offers with a live co-occupant in the same cell -> ACCEPT chosen ->
_pair attempts -> completed trades; plus every market.py rejection branch,
co-location stats and inventory diversity.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def run_one(decider, seed, ticks, n):
    import numpy as np
    from thermobox.contracts import WorldConfig, A_OFFER, A_ACCEPT
    from thermobox.sim import Sim
    from thermobox import market as market_mod
    from thermobox.market import Market
    from thermobox import inventory as inv

    cfg = WorldConfig(seed=seed, width=24, height=24, n_agents=n)
    cfg.decider = decider
    s = Sim(cfg)

    st = dict(
        decider=decider, seed=seed, ticks=ticks, n=n,
        choose_offer=0, choose_accept=0,
        offers_posted=0, accepts_posted=0,
        offer_with_cooccupant=0, accept_with_cooffer_cell=0,
        clear_calls=0, clear_empty_left=0, clear_self_pair=0,
        clear_cand_miss=0, pair_attempts=0,
        pair_early_no_pair=0, pair_trades=0, pair_no_trade=0,
        swap_calls=0, swap_ok=0, swap_remove_short=0,
        swap_no_mutual_gain=0, swap_add_or_mass_fail=0,
        completed_trades=0,
        occ_samples=0, agents_per_occ_sum=0.0,
        cooccupant_share_sum=0.0, diff_goods_share_sum=0.0,
        inv_diversity_sum=0.0,
    )

    OrigClear = Market.clear_cell
    OrigPair = Market._pair
    OrigSwap = Market._swap
    OrigGain = Market._gain

    def clear_wrapper(self, a, offerers, acceptors, tick, rng, chem, know):
        st["clear_calls"] += 1
        left = sorted({int(i) for i in offerers if a["alive"][i]})
        if not left:
            st["clear_empty_left"] += 1  # market.py:218-219
            return []
        right = sorted({int(i) for i in acceptors if a["alive"][i]})
        if len(left) == len(right) == 1 and left[0] == right[0]:
            st["clear_self_pair"] += 1  # market.py:221-222
            return []
        # count agents with no same-cell partner (market.py:228-231 continue)
        for i in left:
            cands = [j for j in right if j != i
                     and a["x"][i] == a["x"][j] and a["y"][i] == a["y"][j]]
            if not cands:
                st["clear_cand_miss"] += 1
        n_before = st["pair_attempts"]
        out = OrigClear(self, a, offerers, acceptors, tick, rng, chem, know)
        st["pair_attempts"] += 0  # attempts counted in _pair wrapper
        return out

    def pair_wrapper(self, a, i, j, tick, rng, chem, know):
        st["pair_attempts"] += 1
        left, right = inv.contents(a, i), inv.contents(a, j)
        goods = sorted(set(left) | set(right))
        if not left or not right or len(goods) < 2:
            st["pair_early_no_pair"] += 1  # market.py:138-148
            return OrigPair(self, a, i, j, tick, rng, chem, know)
        out = OrigPair(self, a, i, j, tick, rng, chem, know)
        if out is not None:
            st["pair_trades"] += 1
        else:
            st["pair_no_trade"] += 1  # market.py:175-198 quote/swap-fail
        return out

    def swap_wrapper(self, a, i, j, c1, q1, c2, q2, bases_i, bases_j):
        st["swap_calls"] += 1
        ok = OrigSwap(self, a, i, j, c1, q1, c2, q2, bases_i, bases_j)
        if ok:
            st["swap_ok"] += 1
            return ok
        # classify the False return (market.py:111-133) from pre-state + gains
        bi, bj = inv.contents(a, i), inv.contents(a, j)
        if bi.get(c1, 0.0) < q1 or bj.get(c2, 0.0) < q2:
            st["swap_remove_short"] += 1  # market.py:112-114
        else:
            ai = dict(bi); aj = dict(bj)
            ai[c1] = ai.get(c1, 0.0) - q1; ai[c2] = ai.get(c2, 0.0) + q2
            aj[c2] = aj.get(c2, 0.0) - q2; aj[c1] = aj.get(c1, 0.0) + q1
            gi = OrigGain(self, bi, ai, bases_i)
            gj = OrigGain(self, bj, aj, bases_j)
            if gi <= 1e-10 or gj <= 1e-10:
                st["swap_no_mutual_gain"] += 1  # market.py:125-127
            else:
                st["swap_add_or_mass_fail"] += 1  # market.py:115-124
        return ok

    Market.clear_cell = clear_wrapper
    Market._pair = pair_wrapper
    Market._swap = swap_wrapper
    try:
        for t in range(ticks):
            s.step()
            st["completed_trades"] = int(s.trades_total)
            # co-location + diversity sample every 10 ticks (cheap)
            if t % 10 == 0:
                a = s.a
                alive = np.flatnonzero(a["alive"])
                if alive.size:
                    loc = (a["y"][alive].astype(np.int64) * 24
                           + a["x"][alive].astype(np.int64))
                    cells, counts = np.unique(loc, return_counts=True)
                    st["occ_samples"] += 1
                    st["agents_per_occ_sum"] += float(counts.mean())
                    with_co = float(np.isin(loc, cells[counts > 1]).mean())
                    st["cooccupant_share_sum"] += with_co
                    # two agents with different goods sharing a cell?
                    idx_of = {c: np.flatnonzero(loc == c) for c in cells[counts > 1]}
                    diff = 0; tot = 0
                    for c, rows in idx_of.items():
                        members = alive[rows]
                        tot += 1
                        goodsets = []
                        for m in members[:4]:
                            goodsets.append({int(x) for x in a["inv_cid"][m]
                                             if x >= 0 and float(
                                                 a["inv_qty"][m][
                                                     a["inv_cid"][m] == x].sum()) > 0})
                        union = set().union(*goodsets) if goodsets else set()
                        if len(union) >= 2:
                            diff += 1
                    st["diff_goods_share_sum"] += (diff / tot if tot else 0.0)
                    div = [len({int(x) for x in a["inv_cid"][m] if x >= 0
                                 and float(a["inv_qty"][m][
                                     a["inv_cid"][m] == x].sum()) > 0})
                           for m in alive]
                    st["inv_diversity_sum"] += float(np.mean(div)) if div else 0.0
        # funnel heads from action counts + final offer table
        ac = s.action_counts
        st["choose_offer"] = int(ac[A_OFFER])
        st["choose_accept"] = int(ac[A_ACCEPT])
        st["decisions_total"] = int(ac.sum())
        # offers posted ~ choices (each OFFER/ACCEPT decision writes _offers;
        # sim.py:1611-1614); outstanding at end:
        st["offers_outstanding_end"] = int(sum(
            1 for d in s._offers.values() if d.get("act") == A_OFFER))
        st["accepts_outstanding_end"] = int(sum(
            1 for d in s._offers.values() if d.get("act") == A_ACCEPT))
        # co-occupancy of final outstanding offers (point sample)
        a = s.a
        alive_ids = set(np.flatnonzero(a["alive"]).tolist())
        off = [i for i, d in s._offers.items()
               if d.get("act") == A_OFFER and i in alive_ids]
        withco = 0
        for i in off:
            xi, yi = int(a["x"][i]), int(a["y"][i])
            if any(j != i and j in alive_ids and int(a["x"][j]) == xi
                   and int(a["y"][j]) == yi for j in alive_ids):
                withco += 1
        st["offer_with_cooccupant"] = withco
        st["offers_posted"] = st["choose_offer"]
        st["accepts_posted"] = st["choose_accept"]
    finally:
        Market.clear_cell = OrigClear
        Market._pair = OrigPair
        Market._swap = OrigSwap
    # derived means
    m = max(1, st["occ_samples"])
    st["agents_per_occupied_cell"] = st["agents_per_occ_sum"] / m
    st["share_with_cooccupant"] = st["cooccupant_share_sum"] / m
    st["share_cells_diff_goods"] = st["diff_goods_share_sum"] / m
    st["mean_inventory_diversity"] = st["inv_diversity_sum"] / m
    st["elapsed_s"] = 0.0
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--ticks", type=int, default=400)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--decider", nargs="+", default=["legacy", "energy"])
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    t0 = time.perf_counter()
    jobs = [(d, sd, a.ticks, a.n) for d in a.decider for sd in a.seeds]
    results = []
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(run_one, *j) for j in jobs]
        for f, j in zip(futs, jobs):
            try:
                r = f.result()
            except Exception as e:  # never lose the whole batch
                r = dict(decider=j[0], seed=j[1], error=repr(e))
            results.append(r)
    dt = time.perf_counter() - t0
    for r in results:
        r["elapsed_s"] = round(dt / max(1, len(jobs)), 2)
    outdir = ROOT / "reports" / "t1"
    outdir.mkdir(parents=True, exist_ok=True)
    for r in results:
        (outdir / f"funnel_{r['decider']}_seed{r['seed']}.json").write_text(
            json.dumps(r, indent=2), encoding="utf-8")
    # funnel table md
    head = ("| decider | seed | OFFER chosen | ACCEPT chosen | offers posted | "
            "ACCEPT posted | pair attempts | early-no-pair | pair no-trade | "
            "swaps tried | swap ok | completed trades |")
    lines = ["# T1 trade funnel (%d ticks, n=%d)" % (a.ticks, a.n), "",
             head, "|" + "|".join(["---"] * 12) + "|"]
    for r in sorted(results, key=lambda x: (x["decider"], x["seed"])):
        if "error" in r:
            lines.append("| %s | %s | ERROR %s |" % (r["decider"], r["seed"], r["error"]))
            continue
        lines.append("| %s | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d |"
                     % (r["decider"], r["seed"], r["choose_offer"],
                        r["choose_accept"], r["offers_posted"],
                        r["accepts_posted"], r["pair_attempts"],
                        r["pair_early_no_pair"], r["pair_no_trade"],
                        r["swap_calls"], r["swap_ok"], r["completed_trades"]))
    (ROOT / "reports" / "t1_trade_funnel.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("wrote %d json files in %.0fs" % (len(results), dt))


if __name__ == "__main__":
    main()
