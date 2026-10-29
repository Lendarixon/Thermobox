"""W1 signal report: are info-channel signals actually used, and do they matter?

Runs the base Sim (default 24x24, n=300) with the info_channels flag per
seed. Records every (meaning, signal) pair actually emitted by speakers by
wrapping thermobox.channels encode/transmit/decode (no core changes), plus
per-tick agent actions. Computes, per seed:
  - topographic_similarity (meaning vs signal distances)
  - message_entropy over the signal distribution
  - causal_influence: listener action distribution in the tick right after
    hearing a signal vs matched ticks without hearing (same listeners)

Usage:
  venv python (PYTHONPATH=repo root) scripts/signal_report.py \
    --seeds 1,2,3 --ticks 1000 --n 300
"""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--ticks", type=int, default=1000)
    p.add_argument("--n", type=int, default=300)
    p.add_argument("--out", default="reports/w1")
    return p.parse_args(argv)


def run_seed(seed: int, ticks: int, n: int, outdir: str) -> dict:
    from thermobox import channels
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    from thermobox import signal_metrics

    cfg = WorldConfig(seed=seed, width=24, height=24, n_agents=n,
                      max_agents=max(2000, 2 * n), info_channels=True)
    sim = Sim(cfg)

    events = []  # (tick, speaker_id, listener_id, meaning, signal_tuple, decoded, success)
    enc_log = []  # (speaker_row, meaning, pattern_tuple) in call order
    pending = deque()  # FIFO of dicts from transmit, consumed by decode
    state = {"tick": 0}

    orig_encode, orig_transmit, orig_decode = (
        channels.encode, channels.transmit, channels.decode)

    def enc_wrap(lex, speaker, meaning, rng=None):
        pat = orig_encode(lex, speaker, meaning, rng)
        enc_log.append((int(speaker), int(meaning), tuple(int(x) for x in np.asarray(pat).ravel())))
        return pat

    def tx_wrap(pattern, distance, crowding, spec, rng=None):
        out = orig_transmit(pattern, distance, crowding, spec, rng)
        key = tuple(int(x) for x in np.asarray(pattern).ravel())
        meaning = None
        speaker = None
        for sp, m, k in reversed(enc_log):
            if k == key:
                meaning, speaker = m, sp
                break
        pending.append({"meaning": meaning, "signal": key, "speaker": speaker})
        return out

    def dec_wrap(lex, listener, pattern):
        decoded, conf = orig_decode(lex, listener, pattern)
        if pending:
            item = pending.popleft()
        else:
            item = {"meaning": None, "signal": None, "speaker": None}
        if item["meaning"] is not None:
            try:
                sp_id = int(sim.a["id"][item["speaker"]])
            except Exception:
                sp_id = -1
            try:
                li_id = int(sim.a["id"][int(listener)])
            except Exception:
                li_id = -1
            events.append((int(state["tick"]), sp_id, li_id, int(item["meaning"]),
                           tuple(item["signal"]), int(decoded),
                           bool(int(decoded) == int(item["meaning"]))))
        return decoded, conf

    channels.encode, channels.transmit, channels.decode = enc_wrap, tx_wrap, dec_wrap
    try:
        id_snaps = np.zeros((ticks + 1, sim.a["id"].shape[0]), dtype=np.int64)
        act_snaps = np.zeros((ticks + 1, sim.a["id"].shape[0]), dtype=np.int8)
        id_snaps[0] = sim.a["id"]
        act_snaps[0] = sim.a["last_action"]
        for t in range(1, ticks + 1):
            state["tick"] = sim.tick + 1
            sim.step()
            id_snaps[t] = sim.a["id"]
            act_snaps[t] = sim.a["last_action"]
    finally:
        channels.encode, channels.transmit, channels.decode = (
            orig_encode, orig_transmit, orig_decode)

    # (meaning, signal) pairs actually used by speakers.
    # topo is O(n^2): use a seeded subsample for large emission counts.
    used = [(m, s) for (_, _, _, m, s, _, _) in events]
    rng_sub = np.random.default_rng(7000 + seed)
    if len(used) > 1500:
        keep = rng_sub.choice(len(used), size=1500, replace=False)
        sub = [used[i] for i in sorted(keep)]
    else:
        sub = used
    topo_n = len(sub)
    meanings = np.asarray([[m] for m, _ in sub], dtype=float) if sub else np.zeros((0, 1))
    messages = [s for _, s in sub]
    topo = float(signal_metrics.topographic_similarity(meanings, messages)) if sub else 0.0
    ent = float(signal_metrics.message_entropy([s for _, s in used])) if used else 0.0

    # Action lookup: one {agent_id: action} dict per tick (rows get reused).
    tick_maps = []
    for t in range(ticks + 1):
        ids_t = id_snaps[t]
        tick_maps.append({int(aid): int(act) for aid, act in
                          zip(ids_t.tolist(), act_snaps[t].tolist()) if int(aid) > 0})

    def action_at(agent_id, t):
        if t < 0 or t > ticks:
            return None
        return tick_maps[t].get(int(agent_id))
    hear_ticks = {}  # listener_id -> set of ticks
    for (t, _, li, _, _, _, _) in events:
        hear_ticks.setdefault(li, set()).add(t)

    with_actions, without_actions = [], []
    per_signal_with = {}
    for (t, _, li, _, sig, _, _) in events:
        a_with = action_at(li, t + 1)
        if a_with is None:
            continue
        # Matched control: nearest tick c (same listener) with no hear.
        heard = hear_ticks.get(li, set())
        ctrl = None
        for d in range(1, 61):
            for c in (t - d, t + d):
                if c >= 0 and c + 1 <= ticks and c not in heard:
                    if action_at(li, c + 1) is not None:
                        ctrl = c
                        break
            if ctrl is not None:
                break
        if ctrl is None:
            continue
        a_without = action_at(li, ctrl + 1)
        if a_without is None:
            continue
        with_actions.append(a_with)
        without_actions.append(a_without)
        per_signal_with.setdefault(tuple(sig), []).append(a_with)

    ci = float(signal_metrics.causal_influence(
        np.asarray(with_actions), np.asarray(without_actions))) if with_actions else 0.0

    sig_counts = Counter(tuple(s) for _, s in used)
    top_signals = []
    base = np.asarray(without_actions) if without_actions else np.zeros(0)
    for sig, c in sig_counts.most_common(5):
        w = np.asarray(per_signal_with.get(tuple(sig), []))
        tv = float(signal_metrics.causal_influence(w, base)) if (w.size and base.size) else 0.0
        top_signals.append({"signal": [int(x) for x in sig], "n": int(c),
                            "n_with_action": int(w.size), "tv_vs_baseline": tv})

    info_layer = next((l for l in sim.layers if getattr(l, "name", "") == "info"), None)
    layer_metrics = {}
    if info_layer is not None:
        try:
            layer_metrics = {k: float(v) for k, v in info_layer.metrics().items()}
        except Exception:
            pass

    result = {
        "seed": seed, "ticks": ticks, "n": n,
        "n_emissions": len(events),
        "n_success": int(sum(1 for e in events if e[6])),
        "success_rate": float(sum(1 for e in events if e[6]) / len(events)) if events else 0.0,
        "n_distinct_signals": len(sig_counts),
        "n_distinct_meanings": len({m for m, _ in used}),
        "topographic_similarity": topo,
        "topo_subsample_n": topo_n,
        "message_entropy_nats": ent,
        "n_hear_action_pairs": len(with_actions),
        "causal_influence_tv": ci,
        "top_signals": top_signals,
        "info_layer_metrics": layer_metrics,
    }
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"signals_seed{seed}.json").open("w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"seed={seed} emissions={len(events)} success={result['success_rate']:.3f} "
          f"topo={topo:.3f} entropy={ent:.3f} CI={ci:.3f} pairs={len(with_actions)}", flush=True)
    return result


def main(argv=None):
    args = parse_args(argv)
    seeds = [int(x) for x in str(args.seeds).split(",") if str(x).strip() != ""]
    outdir = args.out
    results = []
    max_workers = min(len(seeds), os.cpu_count() or 1)
    with ProcessPoolExecutor(max_workers=max_workers) as ex:
        futs = [ex.submit(run_seed, s, args.ticks, args.n, outdir) for s in seeds]
        for f in futs:
            results.append(f.result())
    results.sort(key=lambda r: r["seed"])
    with (Path(outdir) / "signals_summary.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
