import taichi as ti
import numpy as np

I = 8


@ti.kernel
def _cargo_kernel(
    cargo_ids: ti.types.ndarray(dtype=ti.i32, ndim=2),
    cargo_qty: ti.types.ndarray(dtype=ti.f64, ndim=2),
    ci: ti.types.ndarray(dtype=ti.i32, ndim=2),
    cq: ti.types.ndarray(dtype=ti.f64, ndim=2),
    lengths: ti.types.ndarray(dtype=ti.i32, ndim=1),
):
    for j in range(cargo_ids.shape[0]):
        n: ti.i32 = 0
        for s in range(8):
            c: ti.i32 = cargo_ids[j, s]
            q: ti.f64 = cargo_qty[j, s]
            if c < 0 or q <= 0.0:
                continue
            k: ti.i32 = 0
            while k < n and ci[j, k] != c:
                k += 1
            if k == n:
                ci[j, n] = c
                n += 1
            cq[j, k] += q
        for s2 in range(1, 8):
            if s2 >= n:
                break
            k2: ti.i32 = s2
            while k2 > 0 and ci[j, k2] < ci[j, k2 - 1]:
                c2: ti.i32 = ci[j, k2]
                q2: ti.f64 = cq[j, k2]
                ci[j, k2] = ci[j, k2 - 1]
                cq[j, k2] = cq[j, k2 - 1]
                ci[j, k2 - 1] = c2
                cq[j, k2 - 1] = q2
                k2 -= 1
        lengths[j] = n


@ti.kernel
def _count_kernel(
    idx: ti.types.ndarray(dtype=ti.i32, ndim=1),
    cells: ti.types.ndarray(dtype=ti.i32, ndim=1),
    has_cargo: ti.types.ndarray(dtype=ti.i32, ndim=1),
    alive: ti.types.ndarray(dtype=ti.i32, ndim=1),
    member_order: ti.types.ndarray(dtype=ti.i32, ndim=1),
    cell_offsets: ti.types.ndarray(dtype=ti.i32, ndim=1),
    lengths: ti.types.ndarray(dtype=ti.i32, ndim=1),
    counts: ti.types.ndarray(dtype=ti.i32, ndim=1),
):
    for row in range(idx.shape[0]):
        if has_cargo[row] == 0:
            continue
        cell: ti.i32 = cells[row]
        for k in range(cell_offsets[cell], cell_offsets[cell + 1]):
            j: ti.i32 = member_order[k]
            if alive[j] != idx[row] and lengths[j] > 0:
                counts[row] += 1


@ti.kernel
def _fill_kernel(
    idx: ti.types.ndarray(dtype=ti.i32, ndim=1),
    cells: ti.types.ndarray(dtype=ti.i32, ndim=1),
    has_cargo: ti.types.ndarray(dtype=ti.i32, ndim=1),
    alive: ti.types.ndarray(dtype=ti.i32, ndim=1),
    ids: ti.types.ndarray(dtype=ti.i32, ndim=1),
    member_order: ti.types.ndarray(dtype=ti.i32, ndim=1),
    cell_offsets: ti.types.ndarray(dtype=ti.i32, ndim=1),
    ci: ti.types.ndarray(dtype=ti.i32, ndim=2),
    cq: ti.types.ndarray(dtype=ti.f64, ndim=2),
    lengths: ti.types.ndarray(dtype=ti.i32, ndim=1),
    offsets: ti.types.ndarray(dtype=ti.i32, ndim=1),
    mids: ti.types.ndarray(dtype=ti.i32, ndim=1),
    mi: ti.types.ndarray(dtype=ti.i32, ndim=2),
    mq: ti.types.ndarray(dtype=ti.f64, ndim=2),
):
    for row in range(idx.shape[0]):
        if has_cargo[row] == 0:
            continue
        out: ti.i32 = offsets[row]
        cell: ti.i32 = cells[row]
        for k in range(cell_offsets[cell], cell_offsets[cell + 1]):
            j: ti.i32 = member_order[k]
            if alive[j] != idx[row] and lengths[j] > 0:
                mids[out] = ids[j]
                for s in range(8):
                    mi[out, s] = ci[j, s]
                    mq[out, s] = cq[j, s]
                out += 1


def sense_batch(idx, cells, has_cargo, alive, ids, member_order, cell_offsets,
                cargo_ids, cargo_qty):
    idx_a = np.asarray(idx)
    N = idx_a.shape[0]
    A = np.asarray(alive).shape[0]
    idx32 = np.asarray(idx, dtype=np.int32).reshape(N)
    cells32 = np.asarray(cells, dtype=np.int32).reshape(N)
    hc32 = np.asarray(has_cargo, dtype=np.int32).reshape(N)
    alive32 = np.asarray(alive, dtype=np.int32).reshape(A)
    ids32 = np.asarray(ids, dtype=np.int32).reshape(A)
    order32 = np.asarray(member_order, dtype=np.int32).reshape(A)
    coff32 = np.asarray(cell_offsets, dtype=np.int32).reshape(-1)
    cid32 = np.asarray(cargo_ids, dtype=np.int32).reshape(A, I)
    cqty64 = np.asarray(cargo_qty, dtype=np.float64).reshape(A, I)
    ci = np.full((A, I), -1, dtype=np.int32)
    cq = np.zeros((A, I), dtype=np.float64)
    lengths = np.zeros(A, dtype=np.int32)
    _cargo_kernel(cid32, cqty64, ci, cq, lengths)
    counts = np.zeros(N, dtype=np.int32)
    _count_kernel(idx32, cells32, hc32, alive32, order32, coff32, lengths, counts)
    offsets = np.zeros(N + 1, dtype=np.int32)
    offsets[1:] = np.cumsum(counts, dtype=np.int64)
    H = int(offsets[N])
    mids = np.zeros(H, dtype=np.int32)
    mi = np.full((H, I), -1, dtype=np.int32)
    mq = np.zeros((H, I), dtype=np.float64)
    if H > 0:
        _fill_kernel(idx32, cells32, hc32, alive32, ids32, order32, coff32,
                     ci, cq, lengths, offsets, mids, mi, mq)
    return (offsets.astype(np.int64), mids.astype(np.int64),
            mi.astype(np.int64), mq)
