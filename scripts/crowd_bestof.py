"""Crowd best-of-N on the local pool (project 'ббб' recommendations): one llama-server with the crowd_qwen3_4b role
(32 slots), N parallel copies per task with different seeds, automatic selection by tests (pass@N), shortest passing
module is installed. Tasks that nobody solves are listed for the cascade coder -> mellum (see local_llm_pool/README.md).
Usage: python scripts/crowd_bestof.py scripts/qwen_tasks.py [N=24]
GPU rule: one GPU workload at a time: refuses if our Vulkan runner holds the lock; starts/stops the pool server itself."""
import concurrent.futures as cf
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POOL = r"C:\Users\ninja\Desktop\проект ббб\local_llm_pool"
SYS_PY = r"C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe"
VENV_PY = os.path.join(ROOT, "venv", "Scripts", "python.exe")
URL = "http://127.0.0.1:1234/v1/chat/completions"
SYSTEM = "You are a precise Python engineer. Reply with exactly one complete Python module in a single ```python block and nothing else."


def post(prompt, seed):
    body = {"model": "crowd_qwen3_4b", "max_tokens": 1100, "temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
            "seed": seed, "cache_prompt": True,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.loads(r.read().decode("utf-8"))
    return d["choices"][0]["message"].get("content") or ""


def extract(ans):
    m = re.findall(r"```(?:python)?\n(.*?)```", ans, re.S)
    return m[0] if m else ""


def judge(code, test_code):
    d = tempfile.mkdtemp(prefix="qcrowd_")
    try:
        open(os.path.join(d, "cand.py"), "w", encoding="utf-8").write(code)
        open(os.path.join(d, "test_cand.py"), "w", encoding="utf-8").write(test_code)
        env = dict(os.environ, PYTHONPATH=d + os.pathsep + ROOT, PYTHONIOENCODING="utf-8")
        p = subprocess.run([VENV_PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "test_cand.py"], cwd=d, env=env,
                           capture_output=True, text=True, timeout=90)
        return p.returncode == 0
    except Exception:
        return False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    spec = importlib.util.spec_from_file_location("tasks", sys.argv[1])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 24
    if os.path.exists(os.path.join(ROOT, "logs", "gpu.lock")):
        print("REFUSED: our Vulkan GPU lock is held")
        return 3
    print("starting crowd server ...", flush=True)
    r = subprocess.run([SYS_PY, "launch.py", "start", "crowd_qwen3_4b"], cwd=POOL)
    if r.returncode != 0:
        print("server failed")
        return 4
    results = []
    try:
        for t in mod.TASKS:
            t0 = time.time()
            with cf.ThreadPoolExecutor(32) as ex:
                answers = list(ex.map(lambda s: post(t["prompt"], s), range(n)))
            codes = [extract(a) for a in answers]
            with cf.ThreadPoolExecutor(6) as ex:
                oks = list(ex.map(lambda c: judge(c, t["test"]) if c else False, codes))
            good = sorted([(c.count("\n"), c) for c, ok in zip(codes, oks) if ok])
            rec = {"task": t["name"], "n": n, "passed": sum(oks), "sec": round(time.time() - t0, 1)}
            if good:
                target = os.path.join(ROOT, t["target"])
                os.makedirs(os.path.dirname(target), exist_ok=True)
                open(target, "w", encoding="utf-8").write(good[0][1])
                rec["installed"] = t["target"]
            else:
                rec["installed"] = None
            print(json.dumps(rec), flush=True)
            open(os.path.join(ROOT, "logs", "crowd_bestof.jsonl"), "a").write(json.dumps(rec) + "\n")
            results.append(rec)
    finally:
        subprocess.run([SYS_PY, "launch.py", "stop"], cwd=POOL)
    print("SUMMARY", json.dumps(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
