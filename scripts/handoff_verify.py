"""Independent verification of the Qwen3.6 handoff sections by OpenCode muse-spark-1.3 (read-only, ~0.002 USD per section).
For each docs/handoff/<name>.md the verifier gets the report and the exact sources it was written from and lists claims that are
NOT supported by the sources (wrong numbers, invented causes, missing caveats). Output: docs/handoff/<name>.verify.txt
  python scripts/handoff_verify.py [section ...]
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"C:\Users\ninja\Desktop\Thermobox")
EMODE = Path(r"C:\Users\ninja\.claude\skills\emode")
PY = r"C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe"
OUT = ROOT / "docs" / "handoff"
ASK = ("You are a strict fact-checker. File 1 is a report section written by a small model; file 2 holds the ONLY sources it was allowed to use. "
       "List every claim in the report that is not supported by the sources: wrong or altered numbers, invented causes or mechanisms, "
       "claims presented as measured that the sources call a hypothesis or a worker's unverified statement, wrong file names or commands, "
       "and important facts or caveats from the sources that the report omits or contradicts. Quote the report text for each item and "
       "say what the sources actually say. Output at most 15 lines, one issue per line, prefix each line with ERROR or OMISSION; if the report is fully "
       "supported write exactly: NO ISSUES.")


def main():
    names = sys.argv[1:] or sorted(p.name[:-3] for p in OUT.glob("*.md") if not p.name.startswith("INDEX") and "." not in p.name[:-3])
    for name in names:
        report = OUT / (name + ".md")
        src = OUT / (name + ".sources.txt")
        if not report.exists() or not src.exists():
            print("skip", name)
            continue
        req = {"kind": "second", "dir": str(ROOT), "backend": "oc:opencode-go/muse-spark-1.3-contributor",
               "escalation_reason": "Owner asked for independent verification of local-model handoff reports; cheap read-only fact check.",
               "goal": ASK, "done": "list of unsupported claims or NO ISSUES", "files": ["docs/handoff/%s.md" % name, "docs/handoff/%s.sources.txt" % name],
               "needs_files": False, "objective_id": "thermobox-handoff-verify", "sample_kind": "production", "timeout": 300, "total_timeout": 300}
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        json.dump(req, open(path, "w"))
        p = subprocess.run([PY, "emode.py", "run", path], cwd=str(EMODE), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
        os.remove(path)
        out = p.stdout
        try:
            ans = json.loads(out[out.index("{"):]).get("answer", "")
        except Exception:
            ans = out[-1500:]
        (OUT / (name + ".verify.txt")).write_text(ans, encoding="utf-8")
        print(name, "->", ans.strip().replace("\n", " ")[:160], flush=True)


if __name__ == "__main__":
    main()
