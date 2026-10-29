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
    if decider == "energy":
        orig_cme = s._clear_market_energy

        def counting_cme(members, _orig=orig_cme):
            a0 = s.a
            st["energy_proposals"] += sum(
                1 for i in members if a0["alive"][i] and i in s._offers
                and s._offers[i].get("act") in (A_OFFER, A_ACCEPT)
                and "give_cid" in s._offers[i])
            out = _orig(members)
            st["energy_accepted"] += len(out)
            return out

        s._clear_market_energy = counting_cme

    st = dict(
        decider=decider, seed=seed, ticks=ticks, n=n,
        choose_offer=0, choose_accept=0,
        offers_posted=0, accepts_posted=0,
        energy_proposals=0, energy_accepted=0,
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
        causes = {}
        for t in range(ticks):
            s.step()
            for e in s.events:
                if e.get("tick") == s.tick and e.get("type") == "death":
                    c = str(e.get("cause", "unspecified"))
                    causes[c] = causes.get(c, 0) + 1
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
        st["alive_end"] = int(a["alive"].sum())
        st["deaths_by_cause"] = causes
        st["deaths_total"] = int(sum(causes.values()))
        st["births_total"] = int(s.births)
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


def null_energy_run(seed, ticks, n, draws, outdir):
    """Zero-intelligence null for the energy decider (null_model_compare logic).

    Runs Sim with decider=energy, records barter trades, computes the real
    resale share, then builds the zero-intelligence null: for each tick with
    real trades, null_market.simulate on that tick's inventories/cells with
    the same trade count, pooled across ticks. Reports real vs null (mean and
    5/95 percentiles over draws)."""
    import numpy as np
    from collections import Counter
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    from thermobox import null_market
    from thermobox.market import most_traded_share as volume_most_traded

    cfg = WorldConfig(seed=seed, width=24, height=24, n_agents=n,
                      max_agents=max(2000, 2 * n))
    cfg.decider = "energy"
    sim = Sim(cfg)
    all_trades = []
    orig_trade = sim.exchange_audit.trade

    def recording_trade(trade):
        all_trades.append(trade)
        return orig_trade(trade)

    sim.exchange_audit.trade = recording_trade
    snaps = []
    for _ in range(ticks):
        sim.step()
        a = sim.a
        alive = np.flatnonzero(a["alive"])
        ids = a["id"][alive].tolist()
        cell = (a["y"][alive].astype(np.int64) * cfg.width
                + a["x"][alive].astype(np.int64)).tolist()
        legs = []
        for pos, i in enumerate(alive.tolist()):
            for c, q in zip(a["inv_cid"][i].tolist(), a["inv_qty"][i].tolist()):
                if int(c) >= 0 and float(q) > 0:
                    legs.append((pos, int(c), float(q)))
        snaps.append({"ids": ids, "cell": cell, "legs": legs})
    real_null_fmt = [(int(t.a_id), int(t.b_id), int(t.a_cid), float(t.a_qty),
                      int(t.b_cid), float(t.b_qty)) for t in all_trades]
    real_share = float(null_market.resale_share(real_null_fmt))
    audit_row = sim.exchange_audit.snapshot(sim.tick)
    vol_cid, vol_share = volume_most_traded(all_trades)
    result = {
        "seed": seed, "ticks": ticks, "n": n, "decider": "energy",
        "n_trades": len(all_trades),
        "real_resale_share": real_share,
        "menger_volume_most_traded_cid": int(vol_cid),
        "menger_volume_most_traded_share": float(vol_share),
        "menger_audit_leader_cid": int(audit_row["marketable_good_cid"]),
        "menger_audit_resale_concentration": float(audit_row["most_traded_share"]),
        "menger_audit_retrade_volume": float(audit_row["retraded_volume"]),
        "menger_audit_retrade_volume_cumulative": float(audit_row["retraded_volume_cumulative"]),
        "menger_audit_retrade_rate": float(audit_row["marketable_good_retrade_rate"]),
        "menger_audit_stability": float(audit_row["marketable_good_stability"]),
        "menger_audit_windows": int(audit_row["marketable_good_windows"]),
        "alive_end": int(sim.a["alive"].sum()),
    }
    cnt = Counter(int(t.tick) for t in all_trades)
    tick_of = {i + 1: i for i in range(ticks)}
    null_shares, null_counts = [], []
    for d in range(draws):
        rng = np.random.default_rng(10000 + seed * 1000 + d)
        pooled = []
        for tick, k in cnt.items():
            idx = tick_of.get(tick)
            if idx is None or k <= 0:
                continue
            sn = snaps[idx]
            if not sn["ids"]:
                continue
            goods = sorted({c for _, c, _ in sn["legs"]})
            if not goods:
                continue
            g2col = {g: jj for jj, g in enumerate(goods)}
            m = np.zeros((len(sn["ids"]), len(goods)), dtype=float)
            for pos, c, q in sn["legs"]:
                m[pos, g2col[c]] += q
            cell = np.asarray(sn["cell"])
            nt = null_market.simulate(m, cell, n_rounds=max(1, int(k)), rng=rng)
            for (ra, rb, go, qo, gi, qi) in nt[:int(k)]:
                pooled.append((int(sn["ids"][ra]), int(sn["ids"][rb]),
                               int(goods[go]), float(qo),
                               int(goods[gi]), float(qi)))
        null_counts.append(len(pooled))
        null_shares.append(float(null_market.resale_share(pooled)))
    result["null_draws"] = draws
    result["null_resale_mean"] = float(np.mean(null_shares)) if null_shares else 0.0
    result["null_resale_p5"] = float(np.percentile(null_shares, 5)) if null_shares else 0.0
    result["null_resale_p95"] = float(np.percentile(null_shares, 95)) if null_shares else 0.0
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--ticks", type=int, default=400)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--decider", nargs="+", default=["legacy", "energy"])
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--outdir", default="reports/t2")
    ap.add_argument("--with-null", action="store_true",
                    help="run the energy resale-vs-ZI-null comparison too")
    ap.add_argument("--draws", type=int, default=20)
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
    outdir = ROOT / a.outdir
    outdir.mkdir(parents=True, exist_ok=True)
    for r in results:
        (outdir / f"funnel_{r['decider']}_seed{r['seed']}.json").write_text(
            json.dumps(r, indent=2), encoding="utf-8")
    # funnel table md
    head = ("| decider | seed | OFFER chosen | ACCEPT chosen | offers posted | "
            "ACCEPT posted | pair attempts | early-no-pair | pair no-trade | "
            "swaps tried | swap ok | energy proposals | energy accepted | "
            "completed trades | alive end | deaths | by cause |")
    lines = ["# T2 trade funnel (%d ticks, n=%d)" % (a.ticks, a.n), "",
             head, "|" + "|".join(["---"] * 17) + "|"]
    for r in sorted(results, key=lambda x: (x["decider"], x["seed"])):
        if "error" in r:
            lines.append("| %s | %s | ERROR %s |" % (r["decider"], r["seed"], r["error"]))
            continue
        lines.append("| %s | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d | %s |"
                     % (r["decider"], r["seed"], r["choose_offer"],
                        r["choose_accept"], r["offers_posted"],
                        r["accepts_posted"], r["pair_attempts"],
                        r["pair_early_no_pair"], r["pair_no_trade"],
                        r["swap_calls"], r["swap_ok"],
                        r.get("energy_proposals", 0), r.get("energy_accepted", 0),
                        r["completed_trades"], r.get("alive_end", -1),
                        r.get("deaths_total", -1),
                        json.dumps(r.get("deaths_by_cause", {}))))
    (outdir / "funnel_table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("wrote %d json files in %.0fs" % (len(results), dt))
    if a.with_null:
        null_rows = []
        with ProcessPoolExecutor(max_workers=min(len(a.seeds), a.workers)) as ex:
            futs = [ex.submit(null_energy_run, sd, a.ticks, a.n, a.draws, str(outdir))
                    for sd in a.seeds]
            for f in futs:
                null_rows.append(f.result())
        null_rows.sort(key=lambda r: r["seed"])
        (outdir / "null_energy.json").write_text(
            json.dumps(null_rows, indent=2), encoding="utf-8")
        for r in null_rows:
            print("null energy seed=%(seed)d n_trades=%(n_trades)d "
                  "real_resale=%(real_resale_share).4f null_mean=%(null_resale_mean).4f "
                  "null_p5=%(null_resale_p5).4f null_p95=%(null_resale_p95).4f "
                  "alive=%(alive_end)d" % r)


if __name__ == "__main__":
    main()
