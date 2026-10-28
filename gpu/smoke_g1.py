"""G1 smoke: CPU directly; Vulkan only via scripts/gpu_run.py 120."""
from gpu.smoke_verify import run

if __name__ == "__main__":
    run("g1")
