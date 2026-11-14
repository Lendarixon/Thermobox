"""Batched current-cell sensors; no random generator or chemistry in kernels."""
import numpy as np
from numba import njit, prange
from . import knowledge, genetics
from .contracts import K_PLACE, G_PERCEPT, G_MEMCAP, MEM_SETS, MEM_WAYS


@njit(cache=True, parallel=True)
def observe_kernel(mk, ms, mv, mc, mt, src, hops, bc, br, ba, bn, bw, bf, bt,
                   subj, cid, qty, noise, count, inv_cid, waste_cid, waste_qty,
                   atom_ids, atom_table, genome, energy, health, move, base, tick, E):
    mk, ms, mv, mc, mt, src, hops = mk.copy(), ms.copy(), mv.copy(), mc.copy(), mt.copy(), src.copy(), hops.copy()
    bc, br, ba, bn, bw, bf, bt = bc.copy(), br.copy(), ba.copy(), bn.copy(), bw.copy(), bf.copy(), bt.copy()
    for i in prange(len(count)):
        attn = knowledge.need_attention(float(genome[i, G_MEMCAP])/255., energy[i], health[i], K_PLACE, -1, base)
        seen = np.full(cid.shape[1]+inv_cid.shape[1]+waste_cid.shape[1], -1, np.int64)
        nseen = 0
        for k in range(count[i]+inv_cid.shape[1]+waste_cid.shape[1]):
            if k < count[i]:
                c = cid[i, k]
                if attn > 0:
                    val = np.array((float(c), qty[i, k], move[i]), np.float32)
                    if attn != 1.:
                        perturb = (1.-attn)*.3*abs(float(val[1]))*noise[i, k]
                        val[1] = val[1] + np.float32(perturb)
                    subject = subj[i, k]
                    start = (hash((subject, K_PLACE)) % MEM_SETS)*MEM_WAYS
                    knowledge._write_slot(mk, ms, mv, mc, mt, src, hops, i, start,
                                          K_PLACE, subject, val, attn, tick, -1, 0)
            elif k < count[i]+inv_cid.shape[1]:
                c = inv_cid[i, k-count[i]]
            else:
                s = k-count[i]-inv_cid.shape[1]
                c = waste_cid[i, s] if waste_qty[i, s] > 0 else -1
            if c < 0:
                continue
            found = False
            for s in range(nseen):
                if seen[s] == c:
                    found = True
                    break
            if found:
                continue
            seen[nseen] = c
            nseen += 1
            slot, found = knowledge._census_slot(bc[i], bt[i], c)
            if not found:
                bn[i, slot], bw[i, slot], bf[i, slot], br[i, slot] = 0., 0., 0., -1
            bc[i, slot] = c
            row = np.searchsorted(atom_ids, c)
            ba[i, slot] = atom_table[row]
            if c < E:
                bf[i, slot], bt[i, slot] = 1., tick
    return mk, ms, mv, mc, mt, src, hops, bc, br, ba, bn, bw, bf, bt


from .body_batch import serial_variant
observe_serial = serial_variant(observe_kernel)


def observe_body_batch(sim, idx):
    from .sim import _mix_key
    idx = np.asarray(idx, np.int64)
    if not len(idx):
        return
    a, E, width, height = sim.a, sim.cfg.n_elements, sim.cfg.width, sim.cfg.height
    current = a['y'][idx].astype(np.int64)*width+a['x'][idx]
    cells = np.column_stack((current, current))
    count = np.full(len(idx), E+2, np.int64)
    # Only these two scalar draws consume RNG; preserve the per-agent order.
    for row, i in enumerate(idx):
        radius = int(genetics.trait(a['genome'][i], G_PERCEPT))
        dx = int(sim.rng.integers(-radius, radius+1))
        dy = int(sim.rng.integers(-(radius-abs(dx)), radius-abs(dx)+1))
        x, y = int(a['x'][i])+dx, int(a['y'][i])+dy
        if 0 <= x < width and 0 <= y < height and y*width+x != current[row]:
            cells[row, 1], count[row] = y*width+x, 2*(E+2)
    subj = (cells[:, :, None]*(E+2)+np.arange(E+2)).reshape((len(idx), -1))
    cid = np.broadcast_to(np.r_[sim.eco.bio_cids, np.arange(E)], (len(idx), 2, E+2)).reshape(subj.shape).copy()
    qty = np.concatenate((sim.eco.bio[cells].astype(np.float64), sim.eco.stock[cells].astype(np.float64)), axis=2).reshape(subj.shape)
    key = np.full(subj.shape, np.uint64(0x6A09E667F3BCC909))
    for part in (np.uint64(K_PLACE), subj.astype(np.uint64), np.uint64(sim.tick),
                 np.uint64(0xFFFFFFFFFFFFFFFF), np.uint64(0), np.uint64(1)):
        key = _mix_key(key, part)
    u = ((key >> np.uint64(32)).astype(np.float64)+.5)/4294967296.
    v = ((key & np.uint64(0xFFFFFFFF)).astype(np.float64)+.5)/4294967296.
    noise = np.sqrt(-2.*np.log(u))*np.cos(2.*np.pi*v)
    inv_cid = a['inv_cid'][idx]
    wc, wq = sim.eco.waste_cid[current].copy(), sim.eco.waste_qty[current].copy()
    atom_ids = np.unique(np.concatenate((cid.ravel(), inv_cid.ravel(), wc[wq > 0].ravel())))
    atom_ids = atom_ids[atom_ids >= 0]
    atom_table = np.array([sim._body_atoms(int(c)) for c in atom_ids])
    fields = ('m_kind', 'm_subj', 'm_val', 'm_conf', 'm_stamp', 'm_src', 'm_hops',
              'body_m_cid', 'body_m_recipe', 'body_m_atoms', 'body_m_net', 'body_m_work', 'body_m_conf', 'body_m_stamp')
    kernel = observe_kernel if len(idx) >= 256 else observe_serial
    result = kernel(*(a[f][idx] for f in fields), subj, cid, qty, noise, count, inv_cid,
        wc, wq, atom_ids, atom_table, a['genome'][idx], a['energy'][idx], a['health'][idx],
        sim.body_move_work[idx], sim.cfg.base_metab, sim.tick, E)
    for f, values in zip(fields, result):
        a[f][idx] = values
    if not hasattr(sim, 'body_seen_waste'):
        sim.body_seen_waste = {}
    for row, i in enumerate(idx):
        sim.body_seen_waste[int(i)] = (sim.tick, [(int(c), float(q)) for c, q in zip(wc[row], wq[row]) if c >= 0 and q > 0])
