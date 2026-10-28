"""GPU data layout (Taichi). CONTRACT for all gpu/k_*.py modules. Do not change without lead approval.

Rules: all small integer / bool agent fields are stored as i32 (Vulkan portability); floats f32; ids i32 (< 2^31).
Agent field names and trailing shapes are exactly thermobox.contracts.AGENT_FIELDS (the GPU mirror of the CPU arrays).
Cell fields mirror thermobox.ecology.Ecology arrays. Default backend for development and unit tests is ti.cpu;
Vulkan is used ONLY through scripts/gpu_run.py (global lock, one GPU process at a time, see gpu-safety).
"""
from __future__ import annotations
import numpy as np
import taichi as ti
from thermobox.contracts import AGENT_FIELDS, CELL_WASTE_SLOTS

_INIT = {"done": False, "arch": None}


def init(arch="cpu", **kw):
    """Initialise Taichi once. arch: 'cpu' (tests) or 'vulkan' (only from scripts/gpu_run.py)."""
    if _INIT["done"]:
        return _INIT["arch"]
    a = {"cpu": ti.cpu, "vulkan": ti.vulkan}[arch]
    ti.init(arch=a, log_level=ti.WARN, **kw)
    _INIT.update(done=True, arch=arch)
    return arch


def _ti_dtype(np_dtype):
    k = np.dtype(np_dtype).kind
    return ti.f32 if k == "f" else ti.i32     # bool/int8/int16/int32/int64/uint8 -> i32


def _np_dtype(np_dtype):
    return np.float32 if np.dtype(np_dtype).kind == "f" else np.int32


class GpuState:
    """Struct-of-arrays on the device. agents[name] and cells[name] are ti.fields."""

    def __init__(self, n_cap, width, height, n_elements):
        self.n_cap, self.width, self.height, self.n_elements = n_cap, width, height, n_elements
        self.n_cells = width * height
        self.agents = {}
        for name, (dt, shp) in AGENT_FIELDS.items():
            self.agents[name] = ti.field(_ti_dtype(dt), shape=(n_cap,) + tuple(shp))
        C, E = self.n_cells, n_elements
        self.cells = {
            "stock": ti.field(ti.f32, shape=(C, E)),
            "cap": ti.field(ti.f32, shape=(C, E)),
            "bio": ti.field(ti.f32, shape=(C, 2)),
            "terrain": ti.field(ti.i32, shape=(C,)),
            "roughness": ti.field(ti.f32, shape=(C,)),
            "waste_cid": ti.field(ti.i32, shape=(C, CELL_WASTE_SLOTS)),
            "waste_qty": ti.field(ti.f32, shape=(C, CELL_WASTE_SLOTS)),
        }
        # cell binning for neighbour interactions: agents sorted by cell (rebuilt each tick by k_life.bin_agents)
        self.cell_start = ti.field(ti.i32, shape=(C + 1,))
        self.cell_agents = ti.field(ti.i32, shape=(n_cap,))
        # global scalars / counters (atomic targets)
        self.scalars = ti.field(ti.f32, shape=(16,))      # [0]=heat dissipated, [1]=mass emitted ...
        self.counters = ti.field(ti.i32, shape=(16,))     # [0]=alive, [1]=births, [2]=deaths, [3]=violent deaths, [4]=trades
        self.tick = ti.field(ti.i32, shape=())
        self.seed = ti.field(ti.i32, shape=())

    # ---- host <-> device (numpy dict in the CPU layout of contracts.alloc_agents) ----
    def upload_agents(self, a: dict, n=None):
        for name, f in self.agents.items():
            arr = np.asarray(a[name])
            arr = arr[:n] if n is not None else arr
            full = np.zeros(f.shape, dtype=_np_dtype(arr.dtype))
            full[: arr.shape[0]] = arr.astype(full.dtype)
            f.from_numpy(full)

    def download_agents(self, n=None) -> dict:
        out = {}
        for name, f in self.agents.items():
            v = f.to_numpy()
            out[name] = v[:n] if n is not None else v
        return out

    def upload_cells(self, eco):
        c = self.cells
        c["stock"].from_numpy(np.asarray(eco.stock, np.float32))
        c["cap"].from_numpy(np.asarray(eco.cap, np.float32))
        c["bio"].from_numpy(np.asarray(eco.bio, np.float32))
        c["terrain"].from_numpy(np.asarray(eco.terrain).astype(np.int32))
        c["waste_cid"].from_numpy(np.asarray(eco.waste_cid).astype(np.int32))
        c["waste_qty"].from_numpy(np.asarray(eco.waste_qty, np.float32))

    def download_cells(self) -> dict:
        return {k: f.to_numpy() for k, f in self.cells.items()}
