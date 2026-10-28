"""Knowledge module for GPU (Taichi CPU/Vulkan).

Port of thermobox/knowledge.py:
- 4-way set associative memory (evicts lowest effective decayed confidence)
- Lazy exponential confidence decay
- Observation writes of K_PLACE for visible cells
- L1 episode compression into confidence-weighted class beliefs
- L2 linear model prediction and surprise-driven SGD updates
- Pairwise exchange with cell binning, trust/hop discounting, lie distortion,
  and deterministic write conflict resolution by smallest agent id.
"""
# Knowledge module for GPU (Taichi CPU/Vulkan)
import math
import os
import numpy as np
import taichi as ti
from thermobox.contracts import (
    MEM_SLOTS, MEM_WAYS, MEM_SETS, PROP_DIM, N_GENES,
    K_EMPTY, K_EPISODE, K_CLASS, K_PROP, K_PLACE, K_TRUST, K_DANGER, K_PRICE, K_RECIPE,
    P_ENERGY_YIELD, P_TOXICITY, P_NUTRITION, P_DEFENSE,
    G_PERCEPT, G_MEMCAP, G_TRUST, G_AGGR,
)
from gpu import rng

DEFAULT_DECAY = 0.002
REPO_HORIZON = 1000

# Stream IDs for counter RNG
STREAM_OBSERVE_DX = 40
STREAM_OBSERVE_DY = 41
STREAM_EXCHANGE_PARTNER = 42
STREAM_EXCHANGE_LIE = 43
STREAM_EXCHANGE_LIE_FLIP = 44


# ---------------------------------------------------------------------------
# Bit-exact CPython Tuple Hash and Keyed Normal
# ---------------------------------------------------------------------------

@ti.func
def py_hash_int(x):
    h = x
    if h == ti.i64(-1):
        h = ti.i64(-2)
    return ti.cast(h, ti.u64)


@ti.func
def py_tuple_hash_2(s, k):
    acc = ti.u64(0x27D4EB2F165667C5)
    
    # item 1: s
    lane1 = py_hash_int(s)
    acc += lane1 * ti.u64(0xC2B2AE3D27D4EB4F)
    acc = (acc << ti.u64(31)) | (acc >> ti.u64(33))
    acc *= ti.u64(0x9E3779B185EBCA87)
    
    # item 2: k
    lane2 = py_hash_int(k)
    acc += lane2 * ti.u64(0xC2B2AE3D27D4EB4F)
    acc = (acc << ti.u64(31)) | (acc >> ti.u64(33))
    acc *= ti.u64(0x9E3779B185EBCA87)
    
    # length = 2
    acc += ti.u64(2) ^ (ti.u64(0x27D4EB2F165667C5) ^ ti.u64(3527539))
    
    res = ti.cast(acc, ti.i64)
    if res == ti.i64(-1):
        res = ti.i64(1546275796)
    return res


@ti.func
def _mix_step(key, part):
    k = key + ti.cast(part, ti.u64) + ti.u64(0x9E3779B97F4A7C15)
    k = (k ^ (k >> ti.u64(30))) * ti.u64(0xBF58476D1CE4E5B9)
    k = (k ^ (k >> ti.u64(27))) * ti.u64(0x94D049BB133111EB)
    k ^= k >> ti.u64(31)
    return k


@ti.func
def normal64(kind, subj, tick, src, hops, component):
    key = ti.u64(0x6A09E667F3BCC909)
    key = _mix_step(key, ti.cast(kind, ti.i64))
    key = _mix_step(key, ti.cast(subj, ti.i64))
    key = _mix_step(key, ti.cast(tick, ti.i64))
    key = _mix_step(key, ti.cast(src, ti.i64))
    key = _mix_step(key, ti.cast(hops, ti.i64))
    key = _mix_step(key, ti.cast(component, ti.i64))
    
    u = (ti.cast(key >> ti.u64(32), ti.f32) + 0.5) / 4294967296.0
    v = (ti.cast(key & ti.u64(0xFFFFFFFF), ti.f32) + 0.5) / 4294967296.0
    return ti.sqrt(-2.0 * ti.log(u)) * ti.cos(2.0 * 3.141592653589793 * v)


# ---------------------------------------------------------------------------
# Set Associativity & Slot Helpers
# ---------------------------------------------------------------------------

@ti.func
def slot_start(subj, kind):
    h = py_tuple_hash_2(ti.cast(subj, ti.i64), ti.cast(kind, ti.i64))
    set_idx = ti.cast(ti.cast(h, ti.u64) & ti.u64(7), ti.i32)
    return set_idx * MEM_WAYS


@ti.func
def best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
              i, start, kind, subj, prop, tick, decay, check_prop):
    best = -1
    weight = -1.0
    for slot in range(start, start + MEM_WAYS):
        if m_kind[i, slot] == kind and m_subj[i, slot] == subj:
            match_prop = 1
            if check_prop != 0:
                if m_val[i, slot, 0] != prop:
                    match_prop = 0
            if match_prop != 0:
                dt = tick - m_stamp[i, slot]
                if dt < 0:
                    dt = 0
                effective = m_conf[i, slot] * ti.exp(-decay * ti.cast(dt, ti.f32))
                if effective > weight:
                    best = slot
                    weight = effective
    return best, weight


@ti.func
def write_slot(m_kind, m_subj, m_val, m_conf, m_stamp, m_src, m_hops,
               i, start, kind, subj,
               val_0, val_1, val_2,
               conf, tick, src, hops):
    check_prop = 1 if kind == K_PROP else 0
    slot, _ = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                        i, start, kind, subj, val_0, tick, DEFAULT_DECAY, check_prop)
    if slot < 0 or kind == K_EPISODE:
        slot = start
        lowest = 1e30
        for candidate in range(start, start + MEM_WAYS):
            if m_kind[i, candidate] == K_EMPTY:
                slot = candidate
                break
            dt = tick - m_stamp[i, candidate]
            if dt < 0:
                dt = 0
            effective = m_conf[i, candidate] * ti.exp(-DEFAULT_DECAY * ti.cast(dt, ti.f32))
            if effective < lowest:
                slot = candidate
                lowest = effective
    m_kind[i, slot] = kind
    m_subj[i, slot] = subj
    m_val[i, slot, 0] = val_0
    m_val[i, slot, 1] = val_1
    m_val[i, slot, 2] = val_2
    m_conf[i, slot] = conf
    m_stamp[i, slot] = tick
    m_src[i, slot] = ti.cast(src, ti.i32)
    h = hops
    if h < 0:
        h = 0
    if h > 127:
        h = 127
    m_hops[i, slot] = h
    return slot


@ti.func
def mem_write(m_kind, m_subj, m_val, m_conf, m_stamp, m_src, m_hops,
              i, kind, subj,
              val_0, val_1, val_2,
              conf, tick, src, hops, attn):
    slot = -1
    c = conf
    if c < 0.0:
        c = 0.0
    if c > 1.0:
        c = 1.0
    c = c * attn
    if c > 0.0 and 0.0 <= attn <= 1.0:
        v0 = val_0
        v1 = val_1
        v2 = val_2
        if attn < 1.0:
            noise_scale = (1.0 - attn) * 0.3
            if kind == K_PROP:
                v1 += noise_scale * ti.abs(v1) * normal64(kind, subj, tick, src, hops, 1)
            elif kind == K_TRUST or kind == K_DANGER:
                v0 += noise_scale * ti.abs(v0) * normal64(kind, subj, tick, src, hops, 0)
            elif kind == K_PLACE or kind == K_RECIPE:
                v1 += noise_scale * ti.abs(v1) * normal64(kind, subj, tick, src, hops, 1)
            else:
                v0 += noise_scale * ti.abs(v0) * normal64(kind, subj, tick, src, hops, 0)
                v1 += noise_scale * ti.abs(v1) * normal64(kind, subj, tick, src, hops, 1)
                v2 += noise_scale * ti.abs(v2) * normal64(kind, subj, tick, src, hops, 2)
        start = slot_start(subj, kind)
        slot = write_slot(m_kind, m_subj, m_val, m_conf, m_stamp, m_src, m_hops,
                          i, start, kind, subj, v0, v1, v2, c, tick, src, hops)
    return slot


@ti.func
def mem_read(m_kind, m_subj, m_val, m_conf, m_stamp,
             i, kind, subj, tick, decay):
    start = slot_start(subj, kind)
    best, conf = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                           i, start, kind, subj, 0.0, tick, decay, 0)
    found = 0
    v0 = 0.0
    v1 = 0.0
    v2 = 0.0
    c = 0.0
    if best >= 0:
        found = 1
        v0 = m_val[i, best, 0]
        v1 = m_val[i, best, 1]
        v2 = m_val[i, best, 2]
        c = conf
    return found, v0, v1, v2, c


@ti.func
def slot_read(m_kind, m_subj, m_val, m_conf, m_stamp,
              i, kind, subj, tick, decay):
    """Alias for mem_read (used by decide/social)."""
    return mem_read(m_kind, m_subj, m_val, m_conf, m_stamp, i, kind, subj, tick, decay)


@ti.func
def need_attention(memcap, energy, health, kind, prop, base_metab):
    cap = 80.0 * base_metab
    hunger = (cap - energy) / cap
    if hunger < 0.0:
        hunger = 0.0
    if hunger > 1.0:
        hunger = 1.0
    baseline = 0.5 + 0.4 * memcap
    relevant = 0
    if kind == K_PLACE:
        relevant = 1
    elif kind == K_PROP and (prop == P_ENERGY_YIELD or prop == P_NUTRITION):
        relevant = 1
    need = 0.0
    if relevant != 0:
        need = hunger
    if kind == K_DANGER or (kind == K_PROP and (prop == P_TOXICITY or prop == P_DEFENSE)):
        if 1.0 - health > need:
            need = 1.0 - health
    not_rel = 1.0 - ti.cast(relevant, ti.f32)
    res = baseline * (1.0 - 0.5 * hunger * not_rel) + (1.0 - baseline) * need
    if res > 1.0:
        res = 1.0
    if res < 0.0:
        res = 0.0
    return res


# ---------------------------------------------------------------------------
# Module Builder: build(st, cfg, **tables)
# ---------------------------------------------------------------------------

def build(st, cfg, **tables):
    """Build knowledge subsystem kernel runner closed over GpuState fields."""
    optimized = bool(tables.get("optimized", os.environ.get("THERMOBOX_G4_OPT", "1") != "0"))
    _BLOCK = int(os.environ.get("THERMOBOX_G4_BLOCK", "128"))
    m_kind = st.agents["m_kind"]
    m_subj = st.agents["m_subj"]
    m_val = st.agents["m_val"]
    m_conf = st.agents["m_conf"]
    m_stamp = st.agents["m_stamp"]
    m_src = st.agents["m_src"]
    m_hops = st.agents["m_hops"]
    l2_w = st.agents["l2_w"]
    l2_b = st.agents["l2_b"]
    a_id = st.agents["id"]
    alive = st.agents["alive"]
    x = st.agents["x"]
    y = st.agents["y"]
    energy = st.agents["energy"]
    health = st.agents["health"]
    genome = st.agents["genome"]
    
    cell_bio = st.cells["bio"]
    cell_start = st.cell_start
    cell_agents = st.cell_agents
    
    n_cap = st.n_cap
    width = st.width
    height = st.height
    base_metab = float(cfg.base_metab) if hasattr(cfg, "base_metab") else 1.0

    # Intermediate fields for exchange write-conflict resolution
    claim_id = ti.field(ti.i32, shape=(n_cap, MEM_SLOTS))
    cand_target = ti.field(ti.i32, shape=(n_cap, 3))
    cand_recv = ti.field(ti.i32, shape=(n_cap, 3))
    cand_kind = ti.field(ti.i32, shape=(n_cap, 3))
    cand_subj = ti.field(ti.i32, shape=(n_cap, 3))
    cand_val = ti.field(ti.f32, shape=(n_cap, 3, 3))
    cand_conf = ti.field(ti.f32, shape=(n_cap, 3))
    cand_hops = ti.field(ti.i32, shape=(n_cap, 3))

    # Single-pair helper scratch fields
    pair_res = ti.field(ti.i32, shape=(1,))
    l2_pred_buf = ti.field(ti.f32, shape=(PROP_DIM,))
    l2_surprise_buf = ti.field(ti.f32, shape=(1,))
    read_buf_found = ti.field(ti.i32, shape=(1,))
    read_buf_val = ti.field(ti.f32, shape=(3,))
    read_buf_conf = ti.field(ti.f32, shape=(1,))

    # ---------------- Kernel Definitions ----------------

    @ti.kernel
    def k_mem_write(i: ti.i32, kind: ti.i32, subj: ti.i32,
                    v0: ti.f32, v1: ti.f32, v2: ti.f32,
                    conf: ti.f32, tick: ti.i32, src: ti.i64, hops: ti.i32, attn: ti.f32) -> ti.i32:
        return mem_write(m_kind, m_subj, m_val, m_conf, m_stamp, m_src, m_hops,
                         i, kind, subj, v0, v1, v2, conf, tick, src, hops, attn)

    @ti.kernel
    def k_mem_read(i: ti.i32, kind: ti.i32, subj: ti.i32, tick: ti.i32, decay: ti.f32):
        found, v0, v1, v2, c = mem_read(m_kind, m_subj, m_val, m_conf, m_stamp,
                                        i, kind, subj, tick, decay)
        read_buf_found[0] = found
        read_buf_val[0] = v0
        read_buf_val[1] = v1
        read_buf_val[2] = v2
        read_buf_conf[0] = c

    @ti.kernel
    def k_observe_places(tick: ti.i32, seed: ti.i32):
        ti.loop_config(block_dim=_BLOCK)
        for i in range(n_cap):
            if alive[i] != 0:
                rad_f = 1.0 + 4.0 * (ti.cast(genome[i, G_PERCEPT], ti.f32) / 255.0) + 0.5
                radius = ti.cast(ti.floor(rad_f), ti.i32)
                span_x = 2 * radius + 1
                dx = rng.randint(seed, tick, i, STREAM_OBSERVE_DX, span_x) - radius
                rem_y = radius - ti.abs(dx)
                span_y = 2 * rem_y + 1
                dy = rng.randint(seed, tick, i, STREAM_OBSERVE_DY, span_y) - rem_y
                
                cx = ti.cast(x[i], ti.i32) + dx
                cy = ti.cast(y[i], ti.i32) + dy
                current = ti.cast(y[i], ti.i32) * width + ti.cast(x[i], ti.i32)
                other = -1
                if 0 <= cx < width and 0 <= cy < height:
                    other = cy * width + cx
                    
                attn = need_attention(ti.cast(genome[i, G_MEMCAP], ti.f32) / 255.0,
                                      energy[i], health[i], K_PLACE, -1, base_metab)
                
                for which in range(2):
                    cell = current if which == 0 else other
                    if cell >= 0 and not (which == 1 and cell == current):
                        bio0 = cell_bio[cell, 0]
                        bio1 = cell_bio[cell, 1]
                        kind_idx = 0 if bio0 >= bio1 else 1
                        b_val = bio0 if kind_idx == 0 else bio1
                        v0 = -1.0 - ti.cast(kind_idx, ti.f32)
                        v1 = b_val
                        v2 = 0.0
                        perturbation = ((1.0 - attn) * 0.3 * ti.abs(v1)
                                        * normal64(K_PLACE, cell, tick, ti.i64(-1), 0, 1))
                        v1 += perturbation
                        start = slot_start(cell, K_PLACE)
                        write_slot(m_kind, m_subj, m_val, m_conf, m_stamp, m_src, m_hops,
                                   i, start, K_PLACE, cell, v0, v1, v2, attn, tick, ti.i64(-1), 0)

    @ti.kernel
    def k_compress(tick: ti.i32):
        ti.loop_config(block_dim=_BLOCK)
        for i in range(n_cap):
            if alive[i] != 0:
                for set_idx in range(MEM_SETS):
                    start = set_idx * MEM_WAYS
                    is_full_episode_set = 1
                    subj = m_subj[i, start]
                    for s in range(start, start + MEM_WAYS):
                        if m_kind[i, s] != K_EPISODE or m_subj[i, s] != subj:
                            is_full_episode_set = 0
                    if is_full_episode_set != 0:
                        class_start = slot_start(subj, K_CLASS)
                        weights_sum = 0.0
                        val_sum_0 = 0.0
                        val_sum_1 = 0.0
                        val_sum_2 = 0.0
                        unweighted_sum_0 = 0.0
                        unweighted_sum_1 = 0.0
                        unweighted_sum_2 = 0.0
                        support_count = 0.0
                        prod_unconf = 1.0
                        max_hops = 0
                        first_src = -999999
                        all_src_same = 1
                        
                        # Episode slots
                        for s in range(start, start + MEM_WAYS):
                            dt = tick - m_stamp[i, s]
                            if dt < 0:
                                dt = 0
                            w = m_conf[i, s] * ti.exp(-DEFAULT_DECAY * ti.cast(dt, ti.f32))
                            weights_sum += w
                            val_sum_0 += w * m_val[i, s, 0]
                            val_sum_1 += w * m_val[i, s, 1]
                            val_sum_2 += w * m_val[i, s, 2]
                            unweighted_sum_0 += m_val[i, s, 0]
                            unweighted_sum_1 += m_val[i, s, 1]
                            unweighted_sum_2 += m_val[i, s, 2]
                            support_count += 1.0
                            prod_unconf *= (1.0 - w)
                            if m_hops[i, s] > max_hops:
                                max_hops = m_hops[i, s]
                            s_src = m_src[i, s]
                            if first_src == -999999:
                                first_src = s_src
                            elif s_src != first_src:
                                all_src_same = 0

                        # Existing class slots
                        for s in range(class_start, class_start + MEM_WAYS):
                            if m_kind[i, s] == K_CLASS and m_subj[i, s] == subj:
                                dt = tick - m_stamp[i, s]
                                if dt < 0:
                                    dt = 0
                                w = m_conf[i, s] * ti.exp(-DEFAULT_DECAY * ti.cast(dt, ti.f32))
                                weights_sum += w
                                val_sum_0 += w * m_val[i, s, 0]
                                val_sum_1 += w * m_val[i, s, 1]
                                val_sum_2 += w * m_val[i, s, 2]
                                unweighted_sum_0 += m_val[i, s, 0]
                                unweighted_sum_1 += m_val[i, s, 1]
                                unweighted_sum_2 += m_val[i, s, 2]
                                support_count += 1.0
                                prod_unconf *= (1.0 - w)
                                if m_hops[i, s] > max_hops:
                                    max_hops = m_hops[i, s]
                                s_src = m_src[i, s]
                                if first_src == -999999:
                                    first_src = s_src
                                elif s_src != first_src:
                                    all_src_same = 0

                        mean_0 = 0.0
                        mean_1 = 0.0
                        mean_2 = 0.0
                        if weights_sum > 0.0:
                            mean_0 = val_sum_0 / weights_sum
                            mean_1 = val_sum_1 / weights_sum
                            mean_2 = val_sum_2 / weights_sum
                        elif support_count > 0.0:
                            mean_0 = unweighted_sum_0 / support_count
                            mean_1 = unweighted_sum_1 / support_count
                            mean_2 = unweighted_sum_2 / support_count
                        
                        combined_conf = 1.0 - prod_unconf
                        if combined_conf < 1.17549435e-38:
                            combined_conf = 1.17549435e-38
                        final_src = first_src if all_src_same != 0 else -1
                        
                        # Clear episode slots
                        for s in range(start, start + MEM_WAYS):
                            m_kind[i, s] = K_EMPTY
                            m_conf[i, s] = 0.0
                            m_val[i, s, 0] = 0.0
                            m_val[i, s, 1] = 0.0
                            m_val[i, s, 2] = 0.0
                            m_src[i, s] = -1
                            m_hops[i, s] = 0
                            
                        # Write class slot
                        write_slot(m_kind, m_subj, m_val, m_conf, m_stamp, m_src, m_hops,
                                   i, class_start, K_CLASS, subj,
                                   mean_0, mean_1, mean_2,
                                   combined_conf, tick, ti.cast(final_src, ti.i64), max_hops)

    @ti.kernel
    def k_l2_predict(i: ti.i32, feat: ti.types.vector(8, ti.f32)):
        for p in range(PROP_DIM):
            pred = l2_b[i, p]
            for f in range(8):
                pred += l2_w[i, p, f] * feat[f]
            l2_pred_buf[p] = pred

    @ti.kernel
    def k_l2_update(i: ti.i32, feat: ti.types.vector(8, ti.f32),
                    target: ti.types.vector(PROP_DIM, ti.f32),
                    lr: ti.f32, mask: ti.types.vector(PROP_DIM, ti.f32)):
        sum_weights = 0.0
        sum_sq_err = 0.0
        for p in range(PROP_DIM):
            w = mask[p]
            if w > 0.0:
                pred = l2_b[i, p]
                for f in range(8):
                    pred += l2_w[i, p, f] * feat[f]
                err = target[p] - pred
                sum_sq_err += w * err * err
                sum_weights += w
                step = lr * w * err
                for f in range(8):
                    l2_w[i, p, f] += step * feat[f]
                l2_b[i, p] += step
        surprise = 0.0
        if sum_weights > 0.0:
            surprise = ti.sqrt(sum_sq_err / sum_weights)
        l2_surprise_buf[0] = surprise

    @ti.kernel
    def k_exchange_pair(i: ti.i32, j: ti.i32, tick: ti.i32, seed: ti.i32,
                        trust: ti.f32, lie_prob: ti.f32):
        pair_res[0] = 0
        if i != j and trust > 0.0 and alive[i] != 0 and alive[j] != 0:
            # Pick up to 3 candidate winners iteratively
            w0 = -1
            w1 = -1
            w2 = -1
            
            for pass_num in range(3):
                best_slot_idx = -1
                best_fresh = -1
                best_weight = -1e30
                
                for s in range(MEM_SLOTS):
                    if s != w0 and s != w1 and s != w2:
                        k_kind = m_kind[i, s]
                        if k_kind != K_EMPTY:
                            k_subj = m_subj[i, s]
                            dt = tick - m_stamp[i, s]
                            if dt < 0:
                                dt = 0
                            eff = m_conf[i, s] * ti.exp(-DEFAULT_DECAY * ti.cast(dt, ti.f32))
                            h_exp = ti.cast(m_hops[i, s] + 1, ti.f32)
                            rec = eff * trust * (0.9 ** h_exp)
                            
                            start = slot_start(k_subj, k_kind)
                            check_p = 1 if k_kind == K_PROP else 0
                            b_slot, b_prior = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                                                        j, start, k_kind, k_subj, m_val[i, s, 0],
                                                        tick, DEFAULT_DECAY, check_p)
                            prior_w = b_prior if b_slot >= 0 else 0.0
                            if rec > prior_w:
                                fresh = 1 if b_slot < 0 else 0
                                is_better = 0
                                if best_slot_idx < 0:
                                    is_better = 1
                                else:
                                    if fresh > best_fresh:
                                        is_better = 1
                                    elif fresh == best_fresh:
                                        if eff > best_weight:
                                            is_better = 1
                                        elif eff == best_weight and s < best_slot_idx:
                                            is_better = 1
                                if is_better != 0:
                                    best_slot_idx = s
                                    best_fresh = fresh
                                    best_weight = eff
                if pass_num == 0:
                    w0 = best_slot_idx
                elif pass_num == 1:
                    w1 = best_slot_idx
                elif pass_num == 2:
                    w2 = best_slot_idx

            # Transmit winning candidates
            count = 0
            for cand_step in range(3):
                winner = w0 if cand_step == 0 else (w1 if cand_step == 1 else w2)
                if winner >= 0:
                    k_kind = m_kind[i, winner]
                    k_subj = m_subj[i, winner]
                    v0 = m_val[i, winner, 0]
                    v1 = m_val[i, winner, 1]
                    v2 = m_val[i, winner, 2]
                    dt = tick - m_stamp[i, winner]
                    if dt < 0:
                        dt = 0
                    eff = m_conf[i, winner] * ti.exp(-DEFAULT_DECAY * ti.cast(dt, ti.f32))
                    h_exp = ti.cast(m_hops[i, winner] + 1, ti.f32)
                    conf = eff * trust * (0.9 ** h_exp)
                    
                    start = slot_start(k_subj, k_kind)
                    check_p = 1 if k_kind == K_PROP else 0
                    b_slot, b_prior = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                                                j, start, k_kind, k_subj, v0,
                                                tick, DEFAULT_DECAY, check_p)
                    if not (b_slot >= 0 and b_prior >= conf):
                        stream_lie = STREAM_EXCHANGE_LIE + count * 2
                        stream_flip = STREAM_EXCHANGE_LIE_FLIP + count * 2
                        if rng.uniform(seed, tick, i, stream_lie) < lie_prob:
                            if k_kind == K_PROP:
                                mult = 0.5 if rng.uniform(seed, tick, i, stream_flip) < 0.5 else 1.5
                                v1 *= mult
                            elif k_kind == K_DANGER:
                                clamped = v0
                                if clamped < 0.0:
                                    clamped = 0.0
                                if clamped > 1.0:
                                    clamped = 1.0
                                v0 = 1.0 - clamped
                        if conf > 0.0:
                            final_conf = conf if conf <= 1.0 else 1.0
                            write_slot(m_kind, m_subj, m_val, m_conf, m_stamp, m_src, m_hops,
                                       j, start, k_kind, k_subj, v0, v1, v2,
                                       final_conf, tick, ti.cast(a_id[i], ti.i64), m_hops[i, winner] + 1)
                            count += 1
            pair_res[0] = count

    @ti.kernel
    def k_exchange_init():
        ti.loop_config(block_dim=_BLOCK)
        for j, s in ti.ndrange(n_cap, MEM_SLOTS):
            claim_id[j, s] = 2147483647  # INT32_MAX
        for i in range(n_cap):
            for c in range(3):
                cand_target[i, c] = -1

    @ti.kernel
    def k_exchange_candidates(tick: ti.i32, seed: ti.i32,
                             fixed_trust: ti.f32, use_fixed_trust: ti.i32,
                             fixed_lie: ti.f32, use_fixed_lie: ti.i32):
        ti.loop_config(block_dim=_BLOCK)
        for i in range(n_cap):
            if alive[i] != 0:
                c = ti.cast(y[i], ti.i32) * width + ti.cast(x[i], ti.i32)
                c_start = cell_start[c]
                c_end = cell_start[c + 1]
                cnt = c_end - c_start
                if cnt > 1:
                    my_k = -1
                    for k in range(cnt):
                        if cell_agents[c_start + k] == i:
                            my_k = k
                    if my_k >= 0:
                        r = rng.randint(seed, tick, i, STREAM_EXCHANGE_PARTNER, cnt - 1)
                        partner_idx = c_start + ((my_k + 1 + r) % cnt)
                        j = cell_agents[partner_idx]
                        if alive[j] != 0 and i != j:
                            trust = fixed_trust
                            if use_fixed_trust == 0:
                                sender_id = a_id[i]
                                t_start = slot_start(sender_id, K_TRUST)
                                t_best, _ = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                                                      j, t_start, K_TRUST, sender_id, 0.0,
                                                      tick, DEFAULT_DECAY, 0)
                                if t_best >= 0:
                                    tv = m_val[j, t_best, 0]
                                    if tv < 0.0:
                                        tv = 0.0
                                    if tv > 1.0:
                                        tv = 1.0
                                    trust = tv
                                else:
                                    trust = ti.cast(genome[j, G_TRUST], ti.f32) / 255.0
                                    
                            lie = fixed_lie
                            if use_fixed_lie == 0:
                                aggr = ti.cast(genome[i, G_AGGR], ti.f32) / 255.0
                                tr = ti.cast(genome[i, G_TRUST], ti.f32) / 255.0
                                lie = 0.2 * aggr * (1.0 - tr)
                                
                            if trust > 0.0:
                                # Pick up to 3 candidate winners
                                w0 = -1
                                w1 = -1
                                w2 = -1
                                for pass_num in range(3):
                                    best_slot_idx = -1
                                    best_fresh = -1
                                    best_weight = -1e30
                                    for s in range(MEM_SLOTS):
                                        if s != w0 and s != w1 and s != w2:
                                            k_kind = m_kind[i, s]
                                            if k_kind != K_EMPTY:
                                                k_subj = m_subj[i, s]
                                                dt = tick - m_stamp[i, s]
                                                if dt < 0:
                                                    dt = 0
                                                eff = m_conf[i, s] * ti.exp(-DEFAULT_DECAY * ti.cast(dt, ti.f32))
                                                h_exp = ti.cast(m_hops[i, s] + 1, ti.f32)
                                                rec = eff * trust * (0.9 ** h_exp)
                                                
                                                start = slot_start(k_subj, k_kind)
                                                check_p = 1 if k_kind == K_PROP else 0
                                                b_slot, b_prior = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                                                                            j, start, k_kind, k_subj, m_val[i, s, 0],
                                                                            tick, DEFAULT_DECAY, check_p)
                                                prior_w = b_prior if b_slot >= 0 else 0.0
                                                if rec > prior_w:
                                                    fresh = 1 if b_slot < 0 else 0
                                                    is_better = 0
                                                    if best_slot_idx < 0:
                                                        is_better = 1
                                                    else:
                                                        if fresh > best_fresh:
                                                            is_better = 1
                                                        elif fresh == best_fresh:
                                                            if eff > best_weight:
                                                                is_better = 1
                                                            elif eff == best_weight and s < best_slot_idx:
                                                                is_better = 1
                                                    if is_better != 0:
                                                        best_slot_idx = s
                                                        best_fresh = fresh
                                                        best_weight = eff
                                    if pass_num == 0:
                                        w0 = best_slot_idx
                                    elif pass_num == 1:
                                        w1 = best_slot_idx
                                    elif pass_num == 2:
                                        w2 = best_slot_idx
                                        
                                # Process winning candidates and register atomic claims
                                claimed_count = 0
                                s_taken0 = -1
                                s_taken1 = -1
                                
                                for cand_step in range(3):
                                    winner = w0 if cand_step == 0 else (w1 if cand_step == 1 else w2)
                                    if winner >= 0:
                                        k_kind = m_kind[i, winner]
                                        k_subj = m_subj[i, winner]
                                        v0 = m_val[i, winner, 0]
                                        v1 = m_val[i, winner, 1]
                                        v2 = m_val[i, winner, 2]
                                        dt = tick - m_stamp[i, winner]
                                        if dt < 0:
                                            dt = 0
                                        eff = m_conf[i, winner] * ti.exp(-DEFAULT_DECAY * ti.cast(dt, ti.f32))
                                        h_exp = ti.cast(m_hops[i, winner] + 1, ti.f32)
                                        conf = eff * trust * (0.9 ** h_exp)
                                        
                                        start = slot_start(k_subj, k_kind)
                                        check_p = 1 if k_kind == K_PROP else 0
                                        b_slot, b_prior = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                                                                    j, start, k_kind, k_subj, v0,
                                                                    tick, DEFAULT_DECAY, check_p)
                                        if not (b_slot >= 0 and b_prior >= conf):
                                            stream_lie = STREAM_EXCHANGE_LIE + claimed_count * 2
                                            stream_flip = STREAM_EXCHANGE_LIE_FLIP + claimed_count * 2
                                            if rng.uniform(seed, tick, i, stream_lie) < lie:
                                                if k_kind == K_PROP:
                                                    mult = 0.5 if rng.uniform(seed, tick, i, stream_flip) < 0.5 else 1.5
                                                    v1 *= mult
                                                elif k_kind == K_DANGER:
                                                    clamped = v0
                                                    if clamped < 0.0:
                                                        clamped = 0.0
                                                    if clamped > 1.0:
                                                        clamped = 1.0
                                                    v0 = 1.0 - clamped
                                            if conf > 0.0:
                                                final_conf = conf if conf <= 1.0 else 1.0
                                                # Determine target slot on receiver j
                                                target_slot = b_slot
                                                if target_slot < 0 or k_kind == K_EPISODE:
                                                    target_slot = start
                                                    lowest = 1e30
                                                    for candidate in range(start, start + MEM_WAYS):
                                                        if candidate != s_taken0 and candidate != s_taken1:
                                                            if m_kind[j, candidate] == K_EMPTY:
                                                                target_slot = candidate
                                                                break
                                                            dt_c = tick - m_stamp[j, candidate]
                                                            if dt_c < 0:
                                                                dt_c = 0
                                                            eff_c = m_conf[j, candidate] * ti.exp(-DEFAULT_DECAY * ti.cast(dt_c, ti.f32))
                                                            if eff_c < lowest:
                                                                target_slot = candidate
                                                                lowest = eff_c
                                                if claimed_count == 0:
                                                    s_taken0 = target_slot
                                                elif claimed_count == 1:
                                                    s_taken1 = target_slot
                                                    
                                                cand_target[i, claimed_count] = target_slot
                                                cand_recv[i, claimed_count] = j
                                                cand_kind[i, claimed_count] = k_kind
                                                cand_subj[i, claimed_count] = k_subj
                                                cand_val[i, claimed_count, 0] = v0
                                                cand_val[i, claimed_count, 1] = v1
                                                cand_val[i, claimed_count, 2] = v2
                                                cand_conf[i, claimed_count] = final_conf
                                                cand_hops[i, claimed_count] = m_hops[i, winner] + 1
                                                
                                                # Atomic claim on receiver slot
                                                ti.atomic_min(claim_id[j, target_slot], a_id[i])
                                                claimed_count += 1

    @ti.kernel
    def k_exchange_candidates_fast(tick: ti.i32, seed: ti.i32,
                             fixed_trust: ti.f32, use_fixed_trust: ti.i32,
                             fixed_lie: ti.f32, use_fixed_lie: ti.i32):
        ti.loop_config(block_dim=_BLOCK)
        for position in range(cell_start[st.n_cells]):
            i = cell_agents[position]
            if alive[i] != 0:
                c = ti.cast(y[i], ti.i32) * width + ti.cast(x[i], ti.i32)
                c_start = cell_start[c]
                c_end = cell_start[c + 1]
                cnt = c_end - c_start
                if cnt > 1:
                    my_k = position - c_start
                    if my_k >= 0:
                        r = rng.randint(seed, tick, i, STREAM_EXCHANGE_PARTNER, cnt - 1)
                        partner_idx = c_start + ((my_k + 1 + r) % cnt)
                        j = cell_agents[partner_idx]
                        if alive[j] != 0 and i != j:
                            trust = fixed_trust
                            if use_fixed_trust == 0:
                                sender_id = a_id[i]
                                t_start = slot_start(sender_id, K_TRUST)
                                t_best, _ = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                                                      j, t_start, K_TRUST, sender_id, 0.0,
                                                      tick, DEFAULT_DECAY, 0)
                                if t_best >= 0:
                                    tv = m_val[j, t_best, 0]
                                    if tv < 0.0:
                                        tv = 0.0
                                    if tv > 1.0:
                                        tv = 1.0
                                    trust = tv
                                else:
                                    trust = ti.cast(genome[j, G_TRUST], ti.f32) / 255.0
                                    
                            lie = fixed_lie
                            if use_fixed_lie == 0:
                                aggr = ti.cast(genome[i, G_AGGR], ti.f32) / 255.0
                                tr = ti.cast(genome[i, G_TRUST], ti.f32) / 255.0
                                lie = 0.2 * aggr * (1.0 - tr)
                                
                            if trust > 0.0:
                                # Read each sender slot once. Insertion into a
                                # three-element ranking is equivalent to three
                                # repeated argmax scans (fresh, effective, -slot).
                                # Per-slot results are cached in locals so the
                                # claim pass below reuses them bit-identically
                                # (no writes to m_* happen in between).
                                winners = ti.Vector([-1, -1, -1])
                                freshness = ti.Vector([-1, -1, -1])
                                weights = ti.Vector([-1e30, -1e30, -1e30])
                                slot_rec = ti.Vector.zero(ti.f32, MEM_SLOTS)
                                slot_prior = ti.Vector.zero(ti.f32, MEM_SLOTS)
                                slot_tgt = ti.Vector([-1] * MEM_SLOTS)
                                slot_ok = ti.Vector.zero(ti.i32, MEM_SLOTS)
                                for s in range(MEM_SLOTS):
                                    k_kind = m_kind[i, s]
                                    if k_kind != K_EMPTY:
                                        k_subj = m_subj[i, s]
                                        dt = ti.max(0, tick - m_stamp[i, s])
                                        eff = m_conf[i, s] * ti.exp(-DEFAULT_DECAY * ti.cast(dt, ti.f32))
                                        h_exp = ti.cast(m_hops[i, s] + 1, ti.f32)
                                        rec = eff * trust * (0.9 ** h_exp)
                                        start = slot_start(k_subj, k_kind)
                                        check_p = 1 if k_kind == K_PROP else 0
                                        b_slot, b_prior = best_slot(m_kind, m_subj, m_val, m_conf, m_stamp,
                                                                    j, start, k_kind, k_subj, m_val[i, s, 0],
                                                                    tick, DEFAULT_DECAY, check_p)
                                        prior_w = b_prior if b_slot >= 0 else 0.0
                                        if rec > prior_w:
                                            slot_rec[s] = rec
                                            slot_prior[s] = b_prior
                                            slot_tgt[s] = b_slot
                                            slot_ok[s] = 1
                                            candidate = s
                                            fresh = 1 if b_slot < 0 else 0
                                            weight = eff
                                            for rank in ti.static(range(3)):
                                                better = (winners[rank] < 0 or fresh > freshness[rank]
                                                          or (fresh == freshness[rank] and weight > weights[rank])
                                                          or (fresh == freshness[rank] and weight == weights[rank]
                                                              and candidate < winners[rank]))
                                                if candidate >= 0 and better:
                                                    previous = winners[rank]
                                                    previous_fresh = freshness[rank]
                                                    previous_weight = weights[rank]
                                                    winners[rank] = candidate
                                                    freshness[rank] = fresh
                                                    weights[rank] = weight
                                                    candidate = previous
                                                    fresh = previous_fresh
                                                    weight = previous_weight
                                w0, w1, w2 = winners[0], winners[1], winners[2]

                                # Process winning candidates and register atomic claims
                                claimed_count = 0
                                s_taken0 = -1
                                s_taken1 = -1
                                
                                for cand_step in range(3):
                                    winner = w0 if cand_step == 0 else (w1 if cand_step == 1 else w2)
                                    if winner >= 0 and slot_ok[winner] == 1:
                                        k_kind = m_kind[i, winner]
                                        k_subj = m_subj[i, winner]
                                        v0 = m_val[i, winner, 0]
                                        v1 = m_val[i, winner, 1]
                                        v2 = m_val[i, winner, 2]
                                        conf = slot_rec[winner]
                                        b_slot = slot_tgt[winner]
                                        b_prior = slot_prior[winner]
                                        start = slot_start(k_subj, k_kind)
                                        if not (b_slot >= 0 and b_prior >= conf):
                                            stream_lie = STREAM_EXCHANGE_LIE + claimed_count * 2
                                            stream_flip = STREAM_EXCHANGE_LIE_FLIP + claimed_count * 2
                                            if rng.uniform(seed, tick, i, stream_lie) < lie:
                                                if k_kind == K_PROP:
                                                    mult = 0.5 if rng.uniform(seed, tick, i, stream_flip) < 0.5 else 1.5
                                                    v1 *= mult
                                                elif k_kind == K_DANGER:
                                                    clamped = v0
                                                    if clamped < 0.0:
                                                        clamped = 0.0
                                                    if clamped > 1.0:
                                                        clamped = 1.0
                                                    v0 = 1.0 - clamped
                                            if conf > 0.0:
                                                final_conf = conf if conf <= 1.0 else 1.0
                                                # Determine target slot on receiver j
                                                target_slot = b_slot
                                                if target_slot < 0 or k_kind == K_EPISODE:
                                                    target_slot = start
                                                    lowest = 1e30
                                                    for candidate in range(start, start + MEM_WAYS):
                                                        if candidate != s_taken0 and candidate != s_taken1:
                                                            if m_kind[j, candidate] == K_EMPTY:
                                                                target_slot = candidate
                                                                break
                                                            dt_c = tick - m_stamp[j, candidate]
                                                            if dt_c < 0:
                                                                dt_c = 0
                                                            eff_c = m_conf[j, candidate] * ti.exp(-DEFAULT_DECAY * ti.cast(dt_c, ti.f32))
                                                            if eff_c < lowest:
                                                                target_slot = candidate
                                                                lowest = eff_c
                                                if claimed_count == 0:
                                                    s_taken0 = target_slot
                                                elif claimed_count == 1:
                                                    s_taken1 = target_slot
                                                    
                                                cand_target[i, claimed_count] = target_slot
                                                cand_recv[i, claimed_count] = j
                                                cand_kind[i, claimed_count] = k_kind
                                                cand_subj[i, claimed_count] = k_subj
                                                cand_val[i, claimed_count, 0] = v0
                                                cand_val[i, claimed_count, 1] = v1
                                                cand_val[i, claimed_count, 2] = v2
                                                cand_conf[i, claimed_count] = final_conf
                                                cand_hops[i, claimed_count] = m_hops[i, winner] + 1
                                                
                                                # Atomic claim on receiver slot
                                                ti.atomic_min(claim_id[j, target_slot], a_id[i])
                                                claimed_count += 1

    @ti.kernel
    def k_exchange_commit(tick: ti.i32):
        ti.loop_config(block_dim=_BLOCK)
        for i in range(n_cap):
            if alive[i] != 0:
                sender_id = a_id[i]
                for c_idx in range(3):
                    s = cand_target[i, c_idx]
                    if s >= 0:
                        j = cand_recv[i, c_idx]
                        if claim_id[j, s] == sender_id:
                            # Deterministic winner by lowest sender id!
                            m_kind[j, s] = cand_kind[i, c_idx]
                            m_subj[j, s] = cand_subj[i, c_idx]
                            m_val[j, s, 0] = cand_val[i, c_idx, 0]
                            m_val[j, s, 1] = cand_val[i, c_idx, 1]
                            m_val[j, s, 2] = cand_val[i, c_idx, 2]
                            m_conf[j, s] = cand_conf[i, c_idx]
                            m_stamp[j, s] = tick
                            m_src[j, s] = sender_id
                            m_hops[j, s] = ti.min(127, ti.max(0, cand_hops[i, c_idx]))

    # ---------------- Object Interface ----------------

    class Knowledge:
        def __init__(self):
            self.st = st
            self.cfg = cfg

        def mem_write(self, i, kind, subj, val, conf, tick=None, src=-1, hops=0, attn=1.0):
            t = st.tick[None] if tick is None else int(tick)
            v = np.asarray(val, dtype=np.float32)
            return k_mem_write(int(i), int(kind), int(subj),
                               float(v[0]), float(v[1]), float(v[2]),
                               float(conf), t, int(src), int(hops), float(attn))

        def mem_read(self, i, kind, subj, tick=None, decay=DEFAULT_DECAY):
            t = st.tick[None] if tick is None else int(tick)
            k_mem_read(int(i), int(kind), int(subj), t, float(decay))
            found = bool(read_buf_found.to_numpy()[0])
            val = read_buf_val.to_numpy().copy()
            conf = float(read_buf_conf.to_numpy()[0])
            return found, val, conf

        def observe_places(self, tick=None, seed=None):
            t = st.tick[None] if tick is None else int(tick)
            s = st.seed[None] if seed is None else int(seed)
            k_observe_places(t, s)

        def compress(self, tick=None):
            t = st.tick[None] if tick is None else int(tick)
            k_compress(t)

        def exchange(self, tick=None, seed=None, trust=None, lie_prob=None):
            t = st.tick[None] if tick is None else int(tick)
            s = st.seed[None] if seed is None else int(seed)
            use_fixed_trust = 0 if trust is None else 1
            f_trust = float(trust) if trust is not None else 1.0
            use_fixed_lie = 0 if lie_prob is None else 1
            f_lie = float(lie_prob) if lie_prob is not None else 0.0
            k_exchange_init()
            if optimized:
                k_exchange_candidates_fast(t, s, f_trust, use_fixed_trust, f_lie, use_fixed_lie)
            else:
                k_exchange_candidates(t, s, f_trust, use_fixed_trust, f_lie, use_fixed_lie)
            k_exchange_commit(t)

        def exchange_pair(self, i, j, tick=None, seed=None, trust=1.0, lie_prob=0.0):
            t = st.tick[None] if tick is None else int(tick)
            s = st.seed[None] if seed is None else int(seed)
            k_exchange_pair(int(i), int(j), t, s, float(trust), float(lie_prob))
            return int(pair_res.to_numpy()[0])

        def l2_predict(self, i, feat):
            f = np.asarray(feat, dtype=np.float32)
            k_l2_predict(int(i), f)
            return l2_pred_buf.to_numpy().copy()

        def l2_update(self, i, feat, true_props, lr, mask):
            f = np.asarray(feat, dtype=np.float32)
            target = np.asarray(true_props, dtype=np.float32)
            # Replace NaNs in target with 0.0 for device vector passing (mask ignores them)
            clean_target = np.nan_to_num(target, nan=0.0).astype(np.float32)
            m = np.asarray(mask, dtype=np.float32)
            k_l2_update(int(i), f, clean_target, float(lr), m)
            return float(l2_surprise_buf.to_numpy()[0])

    return Knowledge()
