"""Run ONE python script on the Vulkan GPU safely: refuses if games/LLM servers are running, takes the global GPU lock,
applies a hard timeout, pauses after. Usage: python scripts/gpu_run.py <timeout_s> <script.py> [args...]
The script must call gpu.layout.init('vulkan') (this runner sets THERMOBOX_GPU=1)."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gpu import gpu_lock  # noqa: E402

BLOCK = ("steam", "ddlc", "eternum", "llama-server", "llama-cli", "ollama", "lmstudio", "blender", "obs64")


def busy():
    out = subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower()
    return [b for b in BLOCK if b in out]


def main():
    timeout = int(sys.argv[1])
    script = sys.argv[2]
    args = sys.argv[3:]
    b = busy()
    if b:
        print("REFUSED: GPU busy/games running:", b)
        return 3
    if not gpu_lock.acquire(600):
        print("REFUSED: GPU lock held")
        return 4
    try:
        env = dict(os.environ, THERMOBOX_GPU="1", THERMOBOX_LOCK_PID=str(os.getpid()), PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, script] + args, env=env, timeout=timeout, cwd=ROOT)
        return p.returncode
    except subprocess.TimeoutExpired:
        print("TIMEOUT: killed after", timeout, "s")
        return 5
    finally:
        gpu_lock.release()
        time.sleep(3)


if __name__ == "__main__":
    sys.exit(main())
