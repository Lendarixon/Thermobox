"""Global lock: only ONE GPU process at a time (gpu-safety). Used by scripts/gpu_run.py."""
import os
import subprocess
import time

LOCK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "gpu.lock")


def _alive(pid):
    try:
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid], capture_output=True, text=True).stdout
        return str(pid) in out
    except Exception:
        return True


def acquire(timeout=600):
    os.makedirs(os.path.dirname(LOCK), exist_ok=True)
    t0 = time.time()
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except FileExistsError:
            try:
                pid = int(open(LOCK).read() or 0)
                if pid and not _alive(pid):
                    os.remove(LOCK)
                    continue
            except Exception:
                pass
            if time.time() - t0 > timeout:
                return False
            time.sleep(2)


def release():
    try:
        os.remove(LOCK)
    except FileNotFoundError:
        pass
