"""W1 null-model comparison: real barter resale vs zero-intelligence null.

Runs the base Sim (default 24x24, n=300) per seed, records every barter
trade via the existing trade records (wraps ExchangeAudit.trade; no core
changes), computes the real resale share (null_market.resale_share) and the
existing Menger/most-traded metrics, then builds a zero-intelligence null:
for each tick that had real trades, null_market.simulate on that tick's
agent inventories and cells with the same number of trades, pooled across
ticks. Reports real vs null (mean and 5/95 percentiles over 20 draws).

Usage:
  venv python (PYTHONPATH=repo root) scripts/null_model_compare.py \
    --seeds 1,2,3 --ticks 1000 --n 300
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--ticks", type=int, default=1000)
    p.add_argument("--n", type=int, default=300)
    p.add_argument("--draws", type=int, default=20)
    p.add_argument("--out", default="reports/w1")
    return p.parse_args(argv)


def run_seed(seed: int, ticks: int, n: int, draws: int, outdir: str) -> dict:
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    from thermobox import null_market
    from thermobox.market import most_traded_share as volume_most_traded

    cfg = WorldConfig(seed=seed, width=24, height=24, n_agents=n,
                      max_agents=max(2000, 2 * n))
    sim = Sim(cfg)

    all_trades = []
    orig_trade = sim.exchange_audit.trade

    def recording_trade(trade):
        all_trades.append(trade)
        return orig_trade(trade)

    sim.exchange_audit.trade = recording_trade

    # Per-tick inventory/cell snapshots for the null (only ticks with trades
    # are used, but snapshots are cheap so take them every tick).
    snaps = []  # list of dicts: ids, cell, legs[(rowpos, cid, qty)]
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

    # Real resale share in null-market tuple format:
    # (giver, receiver, good_out, qty_out, good_in, qty_in).
    real_null_fmt = [(int(t.a_id), int(t.b_id), int(t.a_cid), float(t.a_qty),
                      int(t.b_cid), float(t.b_qty)) for t in all_trades]
    real_share = float(null_market.resale_share(real_null_fmt))

    # Existing Menger / most-traded metrics (no new accounting).
    audit_row = sim.exchange_audit.snapshot(sim.tick)
    vol_cid, vol_share = volume_most_traded(all_trades)
    result = {
        "seed": seed, "ticks": ticks, "n": n,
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
    }

    # inventories/cells, truncate to k trades, pool across ticks.
    # Agent identities are mapped to stable agent ids so pooled resale is
    # comparable to the real pooled computation.
    # Count real trades per tick from recorded trade tick field.
    from collections import Counter
    cnt = Counter(int(t.tick) for t in all_trades)
    tick_of = {}
    # snaps[i] corresponds to state AFTER step i+1 (tick = i+1).
    for i in range(ticks):
        tick_of[i + 1] = i
    null_shares = []
    null_counts = []
    for d in range(draws):
        rng = np.random.default_rng(10000 + seed * 1000 + d)
        pooled = []
        for tick, k in cnt.items():
            idx = tick_of.get(tick)
            if idx is None or k <= 0:
                continue
            s = snaps[idx]
            if not s["ids"]:
                continue
            goods = sorted({c for _, c, _ in s["legs"]})
            if not goods:
                continue
            g2col = {g: j for j, g in enumerate(goods)}
            inv = np.zeros((len(s["ids"]), len(goods)), dtype=float)
            for pos, c, q in s["legs"]:
                inv[pos, g2col[c]] += q
            cell = np.asarray(s["cell"])
            nt = null_market.simulate(inv, cell, n_rounds=max(1, int(k)), rng=rng)
            for (ra, rb, go, qo, gi, qi) in nt[:int(k)]:
                pooled.append((int(s["ids"][ra]), int(s["ids"][rb]),
                               int(goods[go]), float(qo),
                               int(goods[gi]), float(qi)))
        null_counts.append(len(pooled))
        null_shares.append(float(null_market.resale_share(pooled)))
    result["null_draws"] = draws
    result["null_resale_mean"] = float(np.mean(null_shares)) if null_shares else 0.0
    result["null_resale_p5"] = float(np.percentile(null_shares, 5)) if null_shares else 0.0
    result["null_resale_p95"] = float(np.percentile(null_shares, 95)) if null_shares else 0.0
    result["null_resale_shares"] = [float(x) for x in null_shares]
    result["null_n_trades_mean"] = float(np.mean(null_counts)) if null_counts else 0.0

    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"null_seed{seed}.json").open("w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"seed={seed} n_trades={result['n_trades']} "
          f"real_resale={real_share:.4f} "
          f"null_mean={result['null_resale_mean']:.4f} "
          f"null_p5={result['null_resale_p5']:.4f} "
          f"null_p95={result['null_resale_p95']:.4f}", flush=True)
    return result


def main(argv=None):
    args = parse_args(argv)
    seeds = [int(x) for x in str(args.seeds).split(",") if str(x).strip() != ""]
    outdir = args.out
    results = []
    max_workers = min(len(seeds), os.cpu_count() or 1)
    with ProcessPoolExecutor(max_workers=max_workers) as ex:
        futs = [ex.submit(run_seed, s, args.ticks, args.n, args.draws, outdir)
                for s in seeds]
        for f in futs:
            results.append(f.result())
    results.sort(key=lambda r: r["seed"])
    with (Path(outdir) / "null_summary.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
