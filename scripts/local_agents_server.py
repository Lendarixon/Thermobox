"""Start the local llama-server for AGENT use (OpenCode tools): few slots with long context.

  python scripts/local_agents_server.py start [role] [slots] [ctx_per_slot]   (default crowd_qwen3_4b 6 20480)
  python scripts/local_agents_server.py stop
Uses the pool's server_manager (one GPU role at a time; start stops the previous server).
"""
import json, sys
from pathlib import Path
POOL = Path(r"C:\Users\ninja\Desktop\проект ббб\local_llm_pool")
sys.path.insert(0, str(POOL.parent))
import server_manager as sm  # noqa: E402

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "start"
    if cmd == "stop":
        sm.stop_server(); return 0
    role = sys.argv[2] if len(sys.argv) > 2 else "crowd_qwen3_4b"
    slots = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    per = int(sys.argv[4]) if len(sys.argv) > 4 else 20480
    cfg = json.loads((POOL / "pool.json").read_text(encoding="utf-8"))
    r = cfg["roles"][role]
    model = str(Path(cfg["models_dir"]) / r["file"])
    extra = list(r.get("extra_flags", [])) + ["--jinja"]
    ok = sm.start_server(model, alias=role, ctx_size=slots * per, parallel=slots, extra_args=extra)
    print("started" if ok else "FAILED", role, slots, "slots x", per)
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
