"""Task B3b: attribute formation-mode energy drain. Diagnosis only; no core edits.

Method: explicit wrappers around every function that can change agent energy
(snapshot delta per call) + the TrackedEnergy array hook for the one inline
vectorized write (step metabolism). Keyed deltas + e_start must equal e_end.
"""
import json
import inspect
import numpy as np
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool
import thermobox.violence as violence
import thermobox.genetics as genetics

LINES = {
    "sim._pay": "thermobox/sim.py:574 (def 572; move-cost caller 1628)",
    "sim._consume": "thermobox/sim.py:1260 legacy credit; formation debit 1315 / credit 1339 (dispatcher 1241)",
    "sim._reaction": "thermobox/sim.py:1057 legacy debit; formation 1158/1172/1182 (dispatcher 965)",
    "sim._invest": "thermobox/sim.py:1222 (via sim._pay)",
    "sim._die": "thermobox/sim.py:1397 (via sim._pay)",
    "sim._knowledge": "thermobox/sim.py:1497 (repo upkeep)",
    "sim.step(metabolism)": "thermobox/sim.py:1744 (branches 1744/1751/1756)",
    "world_pool.heat": "thermobox/world_pool.py:588 (def 563)",
    "world_pool._honest_pay_heat": "thermobox/world_pool.py:776",
    "violence.seize": "thermobox/violence.py:110 (def 94)",
    "genetics.reproduce": "thermobox/genetics.py:153-154",
}


class TrackedEnergy(np.ndarray):
    def __new__(cls, arr, rec):
        obj = np.asarray(arr).view(cls)
        obj._rec = rec
        return obj

    def __array_finalize__(self, obj):
        self._rec = getattr(obj, "_rec", None)

    def __setitem__(self, key, value):
        rec = getattr(self, "_rec", None)
        if rec is None:
            return super().__setitem__(key, value)
        try:
            old = np.array(np.asarray(self, dtype=np.float64)[key], dtype=np.float64, copy=True)
        except Exception:
            return super().__setitem__(key, value)
        super().__setitem__(key, value)
        try:
            new = np.array(np.asarray(self, dtype=np.float64)[key], dtype=np.float64, copy=False)
        except Exception:
            return
        n = int(np.asarray(self).shape[0])
        try:
            idx = np.arange(n)[key]
        except Exception:
            try:
                idx = np.array([int(key)], dtype=np.int64)
            except Exception:
                return
        idx = np.atleast_1d(np.asarray(idx, dtype=np.int64)).ravel()
        d = (np.atleast_1d(np.asarray(new, dtype=np.float64)).ravel()
             - np.atleast_1d(np.asarray(old, dtype=np.float64)).ravel())
        fr = inspect.currentframe()
        try:
            u = fr.f_back if fr is not None else None
            for _ in range(8):
                if u is None:
                    break
                fn = str(u.f_code.co_filename).replace("\\", "/")
                if "/numpy" in fn or "numpy/" in fn:
                    u = u.f_back
                    continue
                break
            if u is None:
                key_name, loc = "unknown.unknown", "unknown:0"
            else:
                fname = str(u.f_code.co_filename).replace("\\", "/")
                func = str(u.f_code.co_name)
                line = int(u.f_lineno)
                base = fname.rsplit("/", 1)[-1]
                mod = base[:-3] if base.endswith(".py") else base
                if func == "_pay" and mod == "sim":
                    v = u.f_back
                    via = str(v.f_code.co_name) if v is not None else "?"
                    key_name = "sim._pay via %s" % via
                else:
                    key_name = "%s.%s" % (mod, func)
                loc = "%s:%d" % (base, line)
        finally:
            try:
                del fr
            except Exception:
                pass
        t = rec["totals"].setdefault(key_name, np.zeros(n, dtype=np.float64))
        for j, dd in zip(idx.tolist(), d.tolist()):
            if 0 <= int(j) < n and np.isfinite(dd) and dd != 0.0:
                t[int(j)] += float(dd)
        rec["calls"][key_name] = int(rec["calls"].get(key_name, 0)) + 1
        rec["lines"].setdefault(key_name, set()).add(loc)


def selftest():
    rec = {"totals": {}, "calls": {}, "lines": {}}
    pa = TrackedEnergy(np.zeros(12, dtype=np.float32), rec)
    pa[2] = 5.0
    pa[np.array([0, 1])] = np.array([1.0, 2.0])
    got_scalar = float(rec["totals"].get("formation_diag_b.selftest", np.zeros(12))[2])
    got_fancy = [float(rec["totals"].get("formation_diag_b.selftest", np.zeros(12))[i]) for i in (0, 1)]
    return {"scalar_idx2": got_scalar, "fancy_idx01": got_fancy,
            "keys": sorted(rec["totals"]), "calls": dict(rec["calls"])}


def run_case(seed, thermo):
    cfg = WorldConfig(seed=seed, width=4, height=3, n_agents=4, max_agents=12)
    sim = Sim(cfg, thermodynamics=thermo)
    pool = enable_pool(sim)
    n = 4
    m = int(sim.a["energy"].shape[0])
    paths = {}
    calls = {}

    def add(key, deltas):
        t = paths.setdefault(key, np.zeros(m, dtype=np.float64))
        for j, dd in deltas.items():
            t[int(j)] += float(dd)
        calls[key] = int(calls.get(key, 0)) + 1

    def snap():
        return {i: float(sim.a["energy"][i]) for i in range(m)}

    def diff(b, a):
        return {i: (a[i] - b[i]) for i in a if a[i] != b[i]}

    guard = {"n": 0}

    def wrap_bound(obj, name, key):
        orig = getattr(obj, name)

        def w(*a, **k):
            if guard["n"] > 0:
                return orig(*a, **k)
            guard["n"] += 1
            try:
                b = snap()
                r = orig(*a, **k)
                add(key, diff(b, snap()))
                return r
            finally:
                guard["n"] -= 1

        w.__name__ = getattr(orig, "__name__", name)
        setattr(obj, name, w)
        return orig

    saved = {}
    for mod, fname in ((violence, "seize"), (genetics, "reproduce")):
        saved[(mod, fname)] = getattr(mod, fname)
    orig_seize = saved[(violence, "seize")]
    orig_repro = saved[(genetics, "reproduce")]

    def seize_w(a, att, vic, tick, rng, chem, know, cfg):
        if guard["n"] > 0:
            return orig_seize(a, att, vic, tick, rng, chem, know, cfg)
        guard["n"] += 1
        try:
            b = snap()
            r = orig_seize(a, att, vic, tick, rng, chem, know, cfg)
            add("violence.seize", diff(b, snap()))
            return r
        finally:
            guard["n"] -= 1

    def repro_w(*a, **k):
        if guard["n"] > 0:
            return orig_repro(*a, **k)
        guard["n"] += 1
        try:
            b = snap()
            r = orig_repro(*a, **k)
            add("genetics.reproduce", diff(b, snap()))
            return r
        finally:
            guard["n"] -= 1

    hook = {"totals": {}, "calls": {}, "lines": {}}
    try:
        wrap_bound(sim, "_pay", "sim._pay")
        wrap_bound(sim, "_consume", "sim._consume")
        wrap_bound(sim, "_reaction", "sim._reaction")
        wrap_bound(sim, "_invest", "sim._invest")
        wrap_bound(sim, "_die", "sim._die")
        wrap_bound(sim, "_knowledge", "sim._knowledge")
        wrap_bound(pool, "heat", "world_pool.heat")
        if hasattr(pool, "_honest_pay_heat"):
            wrap_bound(pool, "_honest_pay_heat", "world_pool._honest_pay_heat")
        violence.seize = seize_w
        genetics.reproduce = repro_w
        sim.a["energy"] = TrackedEnergy(sim.a["energy"], hook)
        e_start = [float(sim.a["energy"][i]) for i in range(n)]
        for _ in range(40):
            sim.step()
        e_end = [float(sim.a["energy"][i]) for i in range(n)]
    finally:
        violence.seize = saved[(violence, "seize")]
        genetics.reproduce = saved[(genetics, "reproduce")]
    metab = hook["totals"].get("sim.step", np.zeros(m, dtype=np.float64))
    paths["sim.step(metabolism)"] = np.array([float(metab[i]) for i in range(m)])
    out_paths = {}
    for k, v in paths.items():
        out_paths[k] = [round(float(v[i]), 4) for i in range(n)]
    resid = []
    for i in range(n):
        s = sum(float(v[i]) for v in paths.values())
        resid.append(round(float(e_end[i] - e_start[i] - s), 6))
    hook_paths = {}
    for k, v in hook["totals"].items():
        hook_paths[k] = [round(float(v[i]), 4) for i in range(n)]
    return {"e_start": [round(float(x), 4) for x in e_start],
            "e_end": [round(float(x), 4) for x in e_end],
            "paths": out_paths, "calls": dict(calls),
            "hook_paths": hook_paths,
            "hook_lines": {k: sorted(v) for k, v in hook["lines"].items()},
            "residual": resid}


def main():
    st = selftest()
    print("SELFTEST %s" % json.dumps(st))
    out = {"_selftest": st, "_lines": LINES}
    for seed in (1, 3):
        for thermo in ("formation", "legacy"):
            key = "seed%d_%s" % (seed, thermo)
            out[key] = run_case(seed, thermo)
            print("%s residual=%s" % (key, out[key]["residual"]))
    with open("reports/formation_diag_b.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    keys = sorted({k for rk, r in out.items() if not rk.startswith("_") for k in r["paths"]},
                  key=lambda k: -sum(abs(out[rk]["paths"][k][i])
                                     for rk in out if not rk.startswith("_")
                                     for i in range(4) if k in out[rk]["paths"]))
    L = ["# Formation drain attribution (B3b, diagnosis only)"]
    L.append("## Closure: e_start + sum(paths) vs e_end per agent (require |residual|<=1e-4)")
    for rk in ("seed1_formation", "seed1_legacy", "seed3_formation", "seed3_legacy"):
        r = out[rk]
        ok = all(abs(x) <= 1e-4 for x in r["residual"])
        L.append("- %s e_start=%s e_end=%s residual=%s closure=%s" % (
            rk, r["e_start"], r["e_end"], r["residual"], "OK" if ok else "FAIL"))
    L.append("## Drain path -> total per agent (signed; negative=drain)")
    L.append("| path | seed1 formation | seed1 legacy | seed3 formation | seed3 legacy |")
    for k in keys:
        def row(rk):
            return out[rk]["paths"].get(k, [0, 0, 0, 0])
        L.append("| %s | %s | %s | %s | %s |" % (
            k, row("seed1_formation"), row("seed1_legacy"),
            row("seed3_formation"), row("seed3_legacy")))
    mag = []
    for k in keys:
        s = sum(abs(float(out["seed%d_formation" % x]["paths"].get(k, [0] * 4)[i]))
                for x in (1, 3) for i in range(4))
        mag.append((s, k))
    mag.sort(reverse=True)
    L.append("## Top 3 formation drain paths (shown by tracked deltas)")
    for s, k in mag[:3]:
        f = {x: [float(v) for v in out["seed%d_formation" % x]["paths"].get(k, [0] * 4)] for x in (1, 3)}
        g = {x: [float(v) for v in out["seed%d_legacy" % x]["paths"].get(k, [0] * 4)] for x in (1, 3)}
        L.append("- %s (%s): |d|sum=%.2f formation=%s legacy=%s calls=%s" % (
            k, LINES.get(k, "?"), s, f, g,
            {x: out["seed%d_formation" % x]["calls"].get(k, 0) for x in (1, 3)}))
    L.append("## Notes")
    L.append("- Wrappers snapshot agent energy around each call; metabolism is the inline vectorized write keyed sim.step(metabolism) via the array hook. Anything beyond the tracked sums is HYPOTHESIS.")
    L.append("- Hook selftest: %s (diagnoses scalar vs fancy-index capture)." % json.dumps(st))
    open("reports/formation_diag_b.md", "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("wrote reports/formation_diag_b.json + reports/formation_diag_b.md")


if __name__ == "__main__":
    main()
