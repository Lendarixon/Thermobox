import importlib.util, json, os, re
ROOT = r"C:\Users\ninja\Desktop\Thermobox"
spec = importlib.util.spec_from_file_location("tasks", ROOT + r"\scripts\qwen_tasks.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
PY = ROOT + r"\venv\Scripts\python.exe"
reqs = []
for t in m.TASKS:
    name = t["name"]
    mod = "oc_" + name
    test = t["test"].replace("from cand import", "from gpu.%s import" % mod)
    tp = os.path.join(ROOT, "tests", "oc_pilot", "test_%s.py" % name)
    open(tp, "w", encoding="utf-8").write(test)
    goal = t["prompt"] + " Write the module to gpu/%s.py (create the file). The test file tests/oc_pilot/test_%s.py is read-only and will be run against your module by the supervisor." % (mod, name)
    req = {"kind": "code", "dir": ROOT, "rw": True, "backend": "oc:opencode-go/muse-spark-1.3-contributor",
           "escalation_reason": "Owner asked for a pilot of muse-spark-1.3 on tasks with automatic tests; cost about 0.001 USD per task; compare with local crowd.",
           "goal": goal, "done": "tests/oc_pilot/test_%s.py passes" % name, "read_files": ["tests/oc_pilot/test_%s.py" % name],
           "write_files": ["gpu/%s.py" % mod], "check_argv": [PY, "-m", "pytest", "-q", "tests/oc_pilot/test_%s.py" % name],
           "objective_id": "thermobox-oc-pilot", "sample_kind": "experiment", "timeout": 300, "total_timeout": 900, "max_rounds": 3}
    rp = os.path.join(ROOT, "prompts", "oc", "req_%s.json" % name)
    json.dump(req, open(rp, "w"), ensure_ascii=False)
    reqs.append(rp)
print("\n".join(reqs))
