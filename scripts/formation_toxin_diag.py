"""B3c: find what poisons agents in formation mode. Diagnosis only; no core edits.

Same runs as scripts/formation_death_cause.py: seeds 1,3 x thermo formation,legacy,
4 agents, 40 ticks, PoolLayer attached. Wraps (in this script only) every code
path that lowers health and records per-agent per-call health deltas keyed by
path; deltas must reproduce final health to 1e-6. Also records, per consumed
or held compound, cid + P_TOXICITY in formation vs legacy mode + quantity, and
cell temperature at the agent when the pool tracks it.
"""
import sys, os, json
import argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import numpy as np
from thermobox.contracts import (
    WorldConfig, P_TOXICITY, G_TOXRES, A_REST, A_STORE,
)
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool
from thermobox import violence as _violence
from thermobox import inventory as inv

N = 4
TICKS = 40
SEEDS = (1, 3)
THERMOS = ("formation", "legacy")

# Health-write sites (all writes found by grep):
#   thermobox/sim.py:1717  rest/store heal +0.003 (inline in Sim.step)
#   thermobox/sim.py:1737  waste-toxicity exposure -0.0005*exposure (inline)
#   thermobox/sim.py:1398  Sim._die terminal zeroing
#   thermobox/world_pool.py:1411 (legacy) / :1533 (formation) pool heat -0.02*excess
#   thermobox/violence.py:156  combat damage
P_DIE = "sim._die:1398"
P_VIOL = "violence.seize:156"
P_EXPO = "sim.step:exposure:1737"
P_REST = "sim.step:rest-heal:1717"


def run_case(seed, thermo, heatcap="constant"):
    cfg = WorldConfig(seed=seed, width=4, height=3, n_agents=4, max_agents=12)
    sim = Sim(cfg, thermodynamics=thermo)
    pool = enable_pool(sim, **({"heat_capacity": heatcap} if thermo == "formation" else {}))
    heat_line = ("thermobox/world_pool.py:1533" if thermo == "formation"
                 else "thermobox/world_pool.py:1411")
    p_heat = "pool.heat:%s" % heat_line.split(":", 1)[1].split("/")[-1]
    p_heat = "pool.heat(%s)" % heat_line
    a = sim.a
    acc = {P_DIE: np.zeros(N), P_VIOL: np.zeros(N), P_EXPO: np.zeros(N),
           P_REST: np.zeros(N), p_heat: np.zeros(N)}
    calls = {k: np.zeros(N, dtype=int) for k in acc}
    tick_state = {"actions": {}, "viol": np.zeros(N), "rest": np.zeros(N),
                  "expo": np.zeros(N), "die": np.zeros(N), "pool": np.zeros(N)}
    h0 = a["health"][:N].astype(np.float64).copy()
    deaths = []
    cons_log = []          # (tick, agent, cid_consumed, qty)
    held_max = {}          # cid -> max qty held by agents 0..3
    tmax_agent = float("-inf")
    t_at_death = []
    expo_detail = []       # per-tick exposure diagnostics
    max_err = 0.0
    health_snaps = {}      # tick -> per-agent health (ticks 5/15/25/40)

    def bump(path, i, d):
        i = int(i)
        if 0 <= i < N and d != 0.0:
            acc[path][i] += float(d)
            calls[path][i] += 1

    orig_die = sim._die

    def die_wrap(i, cause):
        i = int(i)
        hb = float(a["health"][i]) if 0 <= i < len(a["health"]) else 0.0
        en = float(a["energy"][i]) if 0 <= i < len(a["energy"]) else 0.0
        r = orig_die(i, cause)
        if 0 <= i < N:
            d = float(a["health"][i]) - hb
            acc[P_DIE][i] += d
            calls[P_DIE][i] += 1
            tick_state["die"][i] += d
            deaths.append({"tick": int(sim.tick), "agent": i, "cause": str(cause),
                           "health_before": hb, "energy": en,
                           "cell_T": cell_temp_of(i)})
        return r

    sim._die = die_wrap

    def cell_temp_of(i):
        try:
            w = int(sim.cfg.width)
            cell = int(a["y"][i]) * w + int(a["x"][i])
            return float(np.asarray(pool.T_cell, dtype=np.float64)[cell])
        except Exception:
            return None

    orig_seize = _violence.seize

    def seize_wrap(aa, att, vic, *args, **kwargs):
        att, vic = int(att), int(vic)
        hb = {att: float(aa["health"][att]), vic: float(aa["health"][vic])}
        r = orig_seize(aa, att, vic, *args, **kwargs)
        for k in (att, vic):
            d = float(aa["health"][k]) - hb[k]
            if 0 <= k < N:
                acc[P_VIOL][k] += d
                if d != 0.0:
                    calls[P_VIOL][k] += 1
                tick_state["viol"][k] += d
        return r

    _violence.seize = seize_wrap

    orig_after = pool.after_step

    def after_wrap():
        b = a["health"][:N].astype(np.float64).copy()
        r = orig_after()
        d = a["health"][:N].astype(np.float64) - b
        for i in range(N):
            if d[i] != 0.0:
                acc[p_heat][i] += float(d[i])
                calls[p_heat][i] += 1
            tick_state["pool"][i] += float(d[i])
        return r

    pool.after_step = after_wrap

    orig_choose = sim._choose

    def choose_wrap(idx):
        d = orig_choose(idx)
        for k, v in d.items():
            tick_state["actions"][int(k)] = int(v.get("act", -1))
        return d

    sim._choose = choose_wrap

    base_consume = sim._consume_formation if thermo == "formation" else sim._consume

    def cons_wrap(i, d, learn=True):
        ii = int(i)
        before_cb = dict(getattr(sim, "_consumed_by_good", {}))
        r = base_consume(i, d, learn=learn)
        if ii < N:
            after_cb = dict(getattr(sim, "_consumed_by_good", {}))
            for k, v in after_cb.items():
                gained = float(v) - float(before_cb.get(k, 0.0))
                if gained > 0 and r is not None:
                    cons_log.append((int(sim.tick), ii, int(r), gained))
        return r

    if thermo == "formation":
        sim._consume_formation = cons_wrap
    else:
        sim._consume = cons_wrap

    orig_spoil = sim._spoil_and_deaths

    def spoil_wrap(alive_arr, old_death):
        # Replicate the two inline Sim.step health writes exactly, using the
        # same state the inline code sees (nothing between them and this hook
        # touches waste/genome/cells/alive).
        acts = tick_state["actions"]
        hb_step = tick_state["h_before"]
        for i in range(N):
            if tick_state["actions"].get(i, -1) in (A_REST, A_STORE) and bool(a["alive"][i]):
                base = float(hb_step[i]) + float(tick_state["viol"][i])
                if base < 1.0:
                    new = float(np.float32(min(1.0, base + 0.003)))
                    d = new - base
                    acc[P_REST][i] += d
                    if d != 0.0:
                        calls[P_REST][i] += 1
                    tick_state["rest"][i] += d
        alive_now = np.flatnonzero(a["alive"])
        small = alive_now[alive_now < N]
        if len(small):
            genome = a["genome"][small].astype(np.float64) / 255.0
            w = int(sim.cfg.width)
            cells = (a["y"][small].astype(np.int32) * w + a["x"][small]).astype(int)
            waste = sim.eco.waste_cid
            unique = np.unique(waste[waste >= 0])
            toxicity = np.zeros(max(sim.chem.n_compounds, 1))
            for cid in unique:
                toxicity[int(cid)] = float(sim._properties.properties(int(cid))[P_TOXICITY])
            amounts = sim.eco.waste_qty.astype(np.float64)
            totals = amounts.sum(axis=1)
            toxins = np.divide((toxicity[np.maximum(0, waste)] * amounts).sum(axis=1),
                               totals, out=np.zeros_like(totals), where=totals > 0)
            expo = toxins[cells] * (1.0 - genome[:, int(G_TOXRES)])
            for k, i in enumerate(small.tolist()):
                i = int(i)
                e = float(expo[k])
                hpre = float(hb_step[i]) + float(tick_state["viol"][i]) + float(tick_state["rest"][i])
                new = float(np.float32(max(0.0, hpre - 0.0005 * e)))
                d = new - hpre
                acc[P_EXPO][i] += d
                if d != 0.0:
                    calls[P_EXPO][i] += 1
                tick_state["expo"][i] += d
            if int(sim.tick) in (5, 15, 25):
                expo_detail.append({"tick": int(sim.tick),
                                    "toxins": [round(float(x), 4) for x in toxins[cells]],
                                    "exposure": [round(float(x), 4) for x in expo]})
        return orig_spoil(alive_arr, old_death)

    sim._spoil_and_deaths = spoil_wrap

    orig_step = sim.step

    def step_wrap():
        tick_state["actions"] = {}
        for k in ("viol", "rest", "expo", "die", "pool"):
            tick_state[k] = np.zeros(N)
        tick_state["h_before"] = a["health"][:N].astype(np.float64).copy()
        r = orig_step()
        ha = a["health"][:N].astype(np.float64).copy()
        pred = (tick_state["h_before"] + tick_state["viol"] + tick_state["rest"]
                + tick_state["expo"] + tick_state["die"] + tick_state["pool"])
        err = np.max(np.abs(ha - pred))
        return r, err

    sim.step = step_wrap
    try:
        for t in range(TICKS):
            _, err = sim.step()
            max_err = max(max_err, float(err))
            if int(sim.tick) in (5, 15, 25, 40):
                health_snaps[int(sim.tick)] = [float(x) for x in a["health"][:N].astype(np.float64)]
            w = int(sim.cfg.width)
            for i in range(N):
                if bool(a["alive"][i]):
                    cell = int(a["y"][i]) * w + int(a["x"][i])
                    try:
                        tmax_agent = max(tmax_agent,
                                         float(np.asarray(pool.T_cell, dtype=np.float64)[cell]))
                    except Exception:
                        pass
                for cid, qty in inv.contents(a, i).items():
                    if float(qty) > 0:
                        held_max[int(cid)] = max(held_max.get(int(cid), 0.0), float(qty))
    finally:
        _violence.seize = orig_seize

    hend = a["health"][:N].astype(np.float64).copy()
    # toxicity + structure per compound ever consumed or held
    comp = {}
    for _tick, _ag, cid, qty in cons_log:
        e = comp.setdefault(int(cid), {"consumed": 0.0, "held_max": 0.0})
        e["consumed"] += float(qty)
    for cid, qty in held_max.items():
        e = comp.setdefault(int(cid), {"consumed": 0.0, "held_max": 0.0})
        e["held_max"] = max(e["held_max"], float(qty))
    for cid, e in comp.items():
        try:
            atoms, bonds = sim.chem.graph(int(cid))
            e["atoms"] = [int(x) for x in atoms]
            e["bonds"] = [[int(x) for x in b] for b in bonds]
        except Exception:
            e["atoms"], e["bonds"] = [], []
        try:
            e["P_TOXICITY"] = float(sim._properties.properties(int(cid))[P_TOXICITY])
        except Exception:
            e["P_TOXICITY"] = None
    return {"seed": seed, "thermo": thermo, "heatcap": heatcap,
            "h0": [float(x) for x in h0],
            "hend": [float(x) for x in hend],
            "health_snaps": {str(k): v for k, v in health_snaps.items()},
            "paths": {k: [float(x) for x in v] for k, v in acc.items()},
            "calls": {k: [int(x) for x in v] for k, v in calls.items()},
            "heat_path": p_heat, "max_closure_err": max_err,
            "deaths": deaths, "compounds": {str(k): v for k, v in comp.items()},
            "tmax_agent_cell": tmax_agent, "t_at_death": t_at_death,
            "expo_detail": expo_detail,
            "tolerable_T": float(pool.tolerable_T)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--heatcap", default="constant",
                    choices=["constant", "composition"])
    ap.add_argument("--out", default=os.path.join(ROOT, "reports", "formation_toxin_diag.json"))
    args = ap.parse_args()
    out = {}
    for seed in SEEDS:
        for thermo in THERMOS:
            key = "seed%d_%s" % (seed, thermo)
            out[key] = run_case(seed, thermo, heatcap=args.heatcap)
            print(key, "heatcap=%s" % args.heatcap,
                  "hend=", [round(x, 4) for x in out[key]["hend"]],
                  "err=", out[key]["max_closure_err"], flush=True)
    # cross-mode toxicity match by compound structure
    tox_cmp = []
    for seed in SEEDS:
        f = out["seed%d_formation" % seed]["compounds"]
        g = out["seed%d_legacy" % seed]["compounds"]
        g_by_struct = {}
        for cid, e in g.items():
            g_by_struct.setdefault((tuple(e["atoms"]), tuple(map(tuple, e["bonds"]))), []).append((cid, e))
        for cid, e in f.items():
            key = (tuple(e["atoms"]), tuple(map(tuple, e["bonds"])))
            for lcid, le in g_by_struct.get(key, []):
                tox_cmp.append({"seed": seed, "atoms": e["atoms"],
                                "formation_cid": int(cid), "legacy_cid": int(lcid),
                                "tox_formation": e["P_TOXICITY"], "tox_legacy": le["P_TOXICITY"],
                                "qty_consumed_form": e["consumed"],
                                "qty_consumed_leg": le["consumed"]})
    out["_tox_compare"] = tox_cmp
    out["_heatcap"] = args.heatcap
    with open(args.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote %s tox_pairs=%d" % (args.out, len(tox_cmp)), flush=True)


if __name__ == "__main__":
    main()
