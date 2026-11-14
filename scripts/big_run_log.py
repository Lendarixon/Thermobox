"""Observation log for a big world, no targets: one JSON line per --every ticks (for human/Gemini reading).
Run: venv/Scripts/python.exe -B scripts/big_run_log.py --size large --agents 10000 --seed 1 --ticks 500 --out reports/big/run.jsonl"""
import argparse, json, os, sys, time
from collections import Counter
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import play

ap = argparse.ArgumentParser()
ap.add_argument('--size', default='large'); ap.add_argument('--agents', type=int, default=10000)
ap.add_argument('--seed', type=int, default=1); ap.add_argument('--ticks', type=int, default=500)
ap.add_argument('--every', type=int, default=25); ap.add_argument('--out', required=True)
a = ap.parse_args()
p = play.build_parser()
s = play.build_game(p.parse_args(['--size', a.size, '--agents', str(a.agents), '--seed', str(a.seed)]), p).sim
sym = s.chem.element_symbols; n = len(sym)
out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
x0, y0 = s.a['x'].copy(), s.a['y'].copy()
last_tick = -1; causes = Counter(); kinds = Counter(); traded = Counter(); t0 = time.time(); t_prev = t0
with out.open('w', encoding='utf-8') as f:
    f.write(json.dumps(dict(kind='world', size=a.size, agents=a.agents, seed=a.seed, width=s.cfg.width, height=s.cfg.height,
                            elements=list(sym), planet=str(getattr(s.cfg, 'planet_summary', '')))) + '\n')
    for t in range(1, a.ticks + 1):
        s.step()
        for e in s.events:
            if e.get('tick', -1) > last_tick:
                kinds[e['type']] += 1
                if e['type'] == 'death':
                    causes[e.get('cause')] += 1
        last_tick = s.tick
        for tr in s.trades_window:
            if tr.tick == s.tick:
                traded[(tr.a_cid, tr.b_cid)] += 1
        if t % a.every:
            continue
        al = np.flatnonzero(s.a['alive'])
        cells = s.a['y'][al].astype(np.int64) * s.cfg.width + s.a['x'][al]
        occ = np.bincount(cells, minlength=s.cfg.width * s.cfg.height)
        k = al[al < len(x0)]
        disp = np.abs(s.a['x'][k] - x0[k]) + np.abs(s.a['y'][k] - y0[k])
        ratio = (s.a['body'][al][:, :n] / np.maximum(s.a['body_birth'][al][:, :n], 1e-30)).mean(axis=0) if len(al) else np.zeros(n)
        req = s.a['body_birth'][al[0]][:n] > 0 if len(al) else np.zeros(n, bool)
        held = s.a['inv_cid'][al][s.a['inv_qty'][al] > 0]
        now = time.time()
        f.write(json.dumps(dict(kind='tick', t=t, alive=int(len(al)), births=int(s.births), deaths=int(s.deaths),
            causes=dict(causes), events=dict(kinds), trades_total=int(s.trades_total),
            top_trades=[[int(g), int(h), c] for (g, h), c in traded.most_common(8)],
            body_ratio={sym[j]: round(float(ratio[j]), 3) for j in range(n) if req[j]},
            energy_mean=round(float(s.a['energy'][al].mean()), 3) if len(al) else 0,
            occupied_cells=int((occ > 0).sum()), max_in_cell=int(occ.max()), disp_mean=round(float(disp.mean()), 2) if len(k) else 0, disp_max=int(disp.max()) if len(k) else 0,
            distinct_held=int(len(np.unique(held))), recipes=len(getattr(s, 'body_recipes', [])),
            tick_s=round((now - t_prev) / a.every, 3), wall_s=round(now - t0, 1))) + '\n')
        f.flush(); t_prev = now; causes = Counter(); kinds = Counter(); traded = Counter()
