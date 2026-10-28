"""Counter-based RNG for Taichi kernels (stateless: same (seed, tick, agent, stream) -> same number on every backend).
Use inside kernels / funcs. NumPy reference: ref_hash / ref_uniform (bit-exact with the Taichi version)."""
import numpy as np
import taichi as ti


@ti.func
def hash_u32(x: ti.u32) -> ti.u32:
    # PCG-style integer hash (xorshift-multiply), all arithmetic wraps modulo 2^32
    x = x * ti.u32(747796405) + ti.u32(2891336453)
    w = ((x >> ((x >> ti.u32(28)) + ti.u32(4))) ^ x) * ti.u32(277803737)
    return (w >> ti.u32(22)) ^ w


@ti.func
def mix(seed: ti.i32, tick: ti.i32, i: ti.i32, stream: ti.i32) -> ti.u32:
    h = hash_u32(ti.cast(seed, ti.u32) ^ ti.u32(0x9E3779B9))
    h = hash_u32(h ^ ti.cast(tick, ti.u32))
    h = hash_u32(h ^ (ti.cast(i, ti.u32) * ti.u32(0x85EBCA6B)))
    h = hash_u32(h ^ (ti.cast(stream, ti.u32) * ti.u32(0xC2B2AE35)))
    return h


@ti.func
def uniform(seed: ti.i32, tick: ti.i32, i: ti.i32, stream: ti.i32) -> ti.f32:
    """float32 in [0, 1) from the top 24 bits."""
    return ti.cast(mix(seed, tick, i, stream) >> ti.u32(8), ti.f32) * (1.0 / 16777216.0)


@ti.func
def randint(seed: ti.i32, tick: ti.i32, i: ti.i32, stream: ti.i32, n: ti.i32) -> ti.i32:
    """integer in [0, n) (n > 0)."""
    return ti.cast(uniform(seed, tick, i, stream) * ti.cast(n, ti.f32), ti.i32) % n


# ---- numpy reference (bit-exact) ----
def _u32(x):
    return np.uint32(x & 0xFFFFFFFF)


def ref_hash(x):
    x = np.asarray(x, dtype=np.uint64) & 0xFFFFFFFF
    x = (x * 747796405 + 2891336453) & 0xFFFFFFFF
    sh = ((x >> 28) + 4) & 31
    w = ((((x >> sh) ^ x) & 0xFFFFFFFF) * 277803737) & 0xFFFFFFFF
    return ((w >> 22) ^ w) & 0xFFFFFFFF


def ref_mix(seed, tick, i, stream):
    h = ref_hash((np.uint64(seed & 0xFFFFFFFF)) ^ 0x9E3779B9)
    h = ref_hash(h ^ (np.uint64(tick & 0xFFFFFFFF)))
    h = ref_hash(h ^ ((np.asarray(i, dtype=np.uint64) * 0x85EBCA6B) & 0xFFFFFFFF))
    h = ref_hash(h ^ ((np.uint64(stream) * 0xC2B2AE35) & 0xFFFFFFFF))
    return h


def ref_uniform(seed, tick, i, stream):
    return (np.asarray(ref_mix(seed, tick, i, stream)) >> 8).astype(np.float32) * np.float32(1.0 / 16777216.0)
