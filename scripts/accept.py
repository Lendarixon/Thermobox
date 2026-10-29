"""A0 acceptance script: fast pytest gate + legacy hashes + viability probe."""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "reports" / "accept"
REF_PATH = OUT_DIR / "hash_reference.json"

FAST_FILES = [
    "tests/test_pool_sensing.py",
    "tests/test_pool_thermodynamics.py",
    "tests/test_world_pool.py",
    "tests/test_chem_contact.py",
    "tests/test_ecology.py",
    "tests/test_sim.py",
    "tests/test_world_soil.py",
    "tests/test_world_matter.py",
    "tests/test_ledger.py",
    "tests/test_layers.py",
]


def run_fast():
    t0 = time.time()
    cmd = [sys.executable, "-m", "pytest"] + FAST_FILES + ["-q"]
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    secs = time.time() - t0
    out = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"(\d+)\s+passed", out)
    passed = int(m.group(1)) if m else 0
    m2 = re.search(r"(\d+)\s+failed", out)
    failed = int(m2.group(1)) if m2 else 0
    if passed == 0 and failed == 0:
        failed = 1 if p.returncode != 0 else 0
    tail = "\n".join(out.strip().splitlines()[-5:])
    return {
        "files": FAST_FILES,
        "passed": passed,
        "failed": failed,
        "seconds": round(secs, 1),
        "returncode": p.returncode,
        "tail": tail,
    }


def run_hash():
    t0 = time.time()
    p1 = subprocess.run([sys.executable, "scripts/legacy_cmp_lead.py"],
                        cwd=str(ROOT), capture_output=True, text=True)
    p2 = subprocess.run([sys.executable, "scripts/pool_legacy_hash.py"],
                        cwd=str(ROOT), capture_output=True, text=True)
    secs = time.time() - t0
    s1 = (p1.stdout or "").strip()
    s2 = (p2.stdout or "").strip()
    tok = s1.split()
    h1 = tok[-1] if tok else ""
    n_alive = None
    if len(tok) >= 2:
        try:
            n_alive = int(tok[-2])
        except ValueError:
            n_alive = None
    cur = {
        "legacy_cmp_lead_stdout": s1,
        "legacy_cmp_lead_hash": h1,
        "legacy_cmp_lead_n_alive": n_alive,
        "legacy_cmp_lead_returncode": p1.returncode,
        "legacy_cmp_lead_stderr_tail": (p1.stderr or "").strip()[-500:],
        "pool_legacy_hash": s2.split()[0] if s2.split() else "",
        "pool_legacy_hash_returncode": p2.returncode,
        "pool_legacy_hash_stderr_tail": (p2.stderr or "").strip()[-500:],
        "seconds": round(secs, 1),
    }
    ref_cmp = {k: cur[k] for k in ("legacy_cmp_lead_hash", "legacy_cmp_lead_n_alive", "pool_legacy_hash")}
    created = False
    match = None
    if not REF_PATH.exists():
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        REF_PATH.write_text(json.dumps(ref_cmp, indent=2), encoding="utf-8")
        created = True
    else:
        try:
            ref = json.loads(REF_PATH.read_text(encoding="utf-8"))
        except Exception as e:
            ref = {"_read_error": str(e)}
        match = (ref == ref_cmp)
        cur["reference"] = ref
    cur["reference_created"] = created
    cur["match"] = match
    return cur


def run_viability(ticks):
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    seeds = {}
    t0 = time.time()
    for seed in (1, 2, 3):
        s = Sim(WorldConfig(seed=seed, width=24, height=24, n_agents=300))
        births0, deaths0 = s.births, s.deaths
        causes = {}
        lo = int(s.a["alive"].sum())
        for _ in range(ticks):
            s.step()
            alive = int(s.a["alive"].sum())
            lo = min(lo, alive)
            for e in s.events:
                if e.get("tick") == s.tick and e.get("type") == "death":
                    c = str(e.get("cause", "unspecified"))
                    causes[c] = causes.get(c, 0) + 1
        try:
            drift = float(s.ledger().get("mass_drift", float("nan")))
        except Exception as e:
            drift = "error: %s" % e
        seeds[str(seed)] = {
            "alive_end": int(s.a["alive"].sum()),
            "alive_min": lo,
            "births": int(s.births - births0),
            "deaths_total": int(s.deaths - deaths0),
            "deaths_by_cause": causes,
            "mass_drift": drift,
        }
    return {"ticks": ticks, "width": 24, "height": 24, "n_agents": 300,
            "seeds": seeds, "seconds": round(time.time() - t0, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", default="fast", choices=["fast", "hash", "viability", "all"])
    ap.add_argument("--tag", default="accept")
    ap.add_argument("--ticks", type=int, default=500)
    a = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    res = {"tag": a.tag, "level": a.level, "ticks": a.ticks,
           "fast": None, "hash": None, "viability": None,
           "hash_reference_created": False, "ok": True}
    if a.level in ("fast", "all"):
        res["fast"] = run_fast()
        if res["fast"]["failed"] or res["fast"]["returncode"] != 0:
            res["ok"] = False
    if a.level in ("hash", "all"):
        res["hash"] = run_hash()
        res["hash_reference_created"] = bool(res["hash"]["reference_created"])
        if res["hash"]["match"] is False:
            res["ok"] = False
        if res["hash"]["legacy_cmp_lead_returncode"] != 0 or res["hash"]["pool_legacy_hash_returncode"] != 0:
            res["ok"] = False
    if a.level in ("viability", "all"):
        res["viability"] = run_viability(a.ticks)
    out = OUT_DIR / (a.tag + ".json")
    if out.exists():
        try:
            prev = json.loads(out.read_text(encoding="utf-8"))
            for k in ("fast", "hash", "viability"):
                if res[k] is None and prev.get(k) is not None:
                    res[k] = prev[k]
            if a.level != "all":
                res["ok"] = res.get("ok", True)
                if res["fast"] is not None and (res["fast"]["failed"] or res["fast"]["returncode"] != 0):
                    res["ok"] = False
                if res["hash"] is not None and (res["hash"]["match"] is False
                        or res["hash"]["legacy_cmp_lead_returncode"] != 0
                        or res["hash"]["pool_legacy_hash_returncode"] != 0):
                    res["ok"] = False
        except Exception:
            pass
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    fast_s = "skip" if res["fast"] is None else "%d passed %d failed %.1fs" % (
        res["fast"]["passed"], res["fast"]["failed"], res["fast"]["seconds"])
    if res["hash"] is None:
        hash_s = "skip"
    elif res["hash"]["reference_created"]:
        hash_s = "reference created"
    else:
        hash_s = "match" if res["hash"]["match"] else "DIFFER"
    if res["viability"] is None:
        via_s = "skip"
    else:
        via_s = "; ".join("seed%s alive=%d" % (k, v["alive_end"])
                          for k, v in res["viability"]["seeds"].items())
    for line in ("tag=%s level=%s" % (a.tag, a.level),
                 "fast: " + fast_s,
                 "hash: " + hash_s,
                 "viability: " + via_s,
                 "wrote %s ok=%s" % (out.as_posix(), res["ok"])):
        print(line)
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
