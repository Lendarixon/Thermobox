"""GPU social interactions (Taichi): barter clearing per cell, seizure, and spoilage.

Card G5:
- Barter clearing per cell (random matching of offerers/acceptors, subjective gains by beliefs,
  mass-conserving swaps, price belief writes through G4 funcs).
- Seizure (power/defense from property table, defender advantage, energy cost, loot cap by carry,
  injuries, kills; victim claimed by atomic claiming so a victim is attacked at most once per tick).
- Spoilage (stability-driven decay returning waste to the cell via emit).
- Property table prop[cid, PROP_DIM] and mass[cid] are inputs (built on host from Chem).

All operations strictly conserve mass and charge energy/heat dissipated.
"""
import os
import numpy as np
import taichi as ti
from gpu import rng, k_know
from thermobox.contracts import (
    N_GENES, G_STRENGTH, G_CARRY, G_PERCEPT, G_RISK, G_TIMEPREF, G_TRUST,
    A_IDLE, A_MOVE, A_HARVEST, A_REACT, A_OFFER, A_ACCEPT, A_STORE, A_CONSUME, A_SEIZE,
    K_EMPTY, K_EPISODE, K_CLASS, K_PROP, K_PLACE, K_TRUST, K_DANGER, K_PRICE, K_RECIPE,
    P_ENERGY_YIELD, P_TOXICITY, P_NUTRITION, P_DENSITY, P_HARDNESS, P_STABILITY,
    P_THRESHOLD, P_RETENTION, P_POWER, P_DEFENSE, PROP_DIM,
    INV_SLOTS, MEM_SLOTS, MEM_WAYS, MEM_SETS, CELL_WASTE_SLOTS,
    WorldConfig
)

DEFAULT_DECAY = 0.002

# RNG stream constants
STREAM_BARTER_MATCH = 102
STREAM_BARTER_PERM  = 103
STREAM_LOOT_1       = 110
STREAM_LOOT_2       = 111
STREAM_DETECT       = 112
STREAM_NOISE_1      = 113
STREAM_NOISE_2      = 114
STREAM_COMBAT       = 115
STREAM_DMG_ATT      = 116
STREAM_DMG_VIC      = 117
STREAM_FATAL_ATT    = 118
STREAM_FATAL_VIC    = 119
STREAM_VICTIM_PICK  = 120


def build(st, cfg: WorldConfig, **tables):
    """Build and return Social interaction kernel runner object.
    
    tables:
      prop: array or field of shape (max_compounds, PROP_DIM)
      mass: array or field of shape (max_compounds,)
      chem: optional Chem instance
    """
    optimized = bool(tables.get("optimized", os.environ.get("THERMOBOX_G5_OPT", "1") != "0"))
    n_cap = st.n_cap
    n_cells = st.n_cells
    width = st.width
    height = st.height
    n_elements = st.n_elements
    base_metab = float(cfg.base_metab)

    # Resolve compound tables
    chem = tables.get("chem")
    if "prop" in tables:
        prop_in = tables["prop"]
    elif chem is not None:
        prop_in = np.zeros((chem.n_compounds, PROP_DIM), dtype=np.float32)
        for c in range(chem.n_compounds):
            prop_in[c] = chem.properties(c)
    else:
        prop_in = np.zeros((256, PROP_DIM), dtype=np.float32)

    if "mass" in tables:
        mass_in = tables["mass"]
    elif chem is not None:
        mass_in = np.zeros(chem.n_compounds, dtype=np.float32)
        for c in range(chem.n_compounds):
            mass_in[c] = chem.mass(c)
    else:
        mass_in = np.ones(256, dtype=np.float32)

    max_c = max(256, prop_in.shape[0] if isinstance(prop_in, ti.Field) else len(prop_in),
                mass_in.shape[0] if isinstance(mass_in, ti.Field) else len(mass_in))
    if isinstance(prop_in, ti.Field):
        prop_field = prop_in
    else:
        prop_field = ti.field(ti.f32, shape=(max_c, PROP_DIM))
        prop_arr = np.zeros((max_c, PROP_DIM), dtype=np.float32)
        prop_arr[:len(prop_in)] = prop_in
        prop_field.from_numpy(prop_arr)

    if isinstance(mass_in, ti.Field):
        mass_field = mass_in
    else:
        mass_field = ti.field(ti.f32, shape=(max_c,))
        mass_arr = np.ones((max_c,), dtype=np.float32)
        mass_arr[:len(mass_in)] = mass_in
        mass_field.from_numpy(mass_arr)

    features = tables.get("features")
    if isinstance(features, ti.Field):
        feature_field = features
    else:
        feature_arr = np.zeros((max_c, 8), np.float32)
        if features is not None:
            feature_arr[:len(features)] = features
        elif chem is not None:
            for cid in range(chem.n_compounds):
                feature_arr[cid] = chem.features(cid)
        feature_field = ti.field(ti.f32, shape=(max_c, 8))
        feature_field.from_numpy(feature_arr)

    # Auxiliary tracking fields
    victim_claimed = ti.field(ti.i32, shape=(n_cap,))
    agent_traded = ti.field(ti.i32, shape=(n_cap,))
    spoil_mask = ti.field(ti.i32, shape=(n_cap,))
    cell_counts = ti.field(ti.i32, shape=(n_cells,))
    cell_offsets = ti.field(ti.i32, shape=(n_cells,))
    # Per-compound spoil multiplier for the current dt (LUT: one exp per cid,
    # not one per agent slot). Rebuilt by spoil()/step before each use.
    spoil_decay = ti.field(ti.f32, shape=(max_c,))
    _BLOCK = int(os.environ.get("THERMOBOX_G5_BLOCK", "128"))

    # Agent fields
    a_alive = st.agents["alive"]
    a_id = st.agents["id"]
    a_x = st.agents["x"]
    a_y = st.agents["y"]
    a_energy = st.agents["energy"]
    a_health = st.agents["health"]
    a_genome = st.agents["genome"]
    a_inv_cid = st.agents["inv_cid"]
    a_inv_qty = st.agents["inv_qty"]
    a_inv_age = st.agents["inv_age"]
    a_sat = st.agents["sat"]
    a_m_kind = st.agents["m_kind"]
    a_m_subj = st.agents["m_subj"]
    a_m_val = st.agents["m_val"]
    a_m_conf = st.agents["m_conf"]
    a_m_stamp = st.agents["m_stamp"]
    a_m_src = st.agents["m_src"]
    a_m_hops = st.agents["m_hops"]
    a_l2_b = st.agents["l2_b"]
    a_l2_w = st.agents["l2_w"]
    a_last_act = st.agents["last_action"]
    a_attacked = st.agents["attacked_by"]
    a_kills = st.agents["kills"]

    # Cell fields
    c_stock = st.cells["stock"]
    c_waste_cid = st.cells["waste_cid"]
    c_waste_qty = st.cells["waste_qty"]
    st_cell_start = st.cell_start
    st_cell_agents = st.cell_agents

    # Globals
    st_scalars = st.scalars
    st_counters = st.counters
    st_tick = st.tick
    st_seed = st.seed

    # ---------------- Taichi Funcs ----------------

    from gpu.waste_serial import build as build_emitter
    emit_waste = build_emitter(st, chem=chem, atom_counts=tables.get("atom_counts"),
                              max_compounds=max_c)
    # Integrator supplies persistent, refreshable composition/exergy tables.
    if tables.get("emit_func") is not None:
        emit_waste = tables["emit_func"]

    @ti.func
    def inv_add(i, cid, qty, age):
        stored = 0.0
        if qty > 0.0:
            found_slot = -1
            free_slot = -1
            for s in range(INV_SLOTS):
                c = a_inv_cid[i, s]
                q = a_inv_qty[i, s]
                if c == cid and found_slot < 0:
                    found_slot = s
                if (c < 0 or q <= 0.0) and free_slot < 0:
                    free_slot = s
            if found_slot >= 0:
                q0 = a_inv_qty[i, found_slot]
                a_inv_age[i, found_slot] = (a_inv_age[i, found_slot] * q0 + age * qty) / (q0 + qty)
                a_inv_qty[i, found_slot] = q0 + qty
                stored = qty
            elif free_slot >= 0:
                a_inv_cid[i, free_slot] = cid
                a_inv_qty[i, free_slot] = qty
                a_inv_age[i, free_slot] = age
                stored = qty
        return stored

    @ti.func
    def inv_remove(i, cid, qty):
        removed = 0.0
        if qty > 0.0:
            for s in range(INV_SLOTS):
                if a_inv_cid[i, s] == cid and removed == 0.0:
                    q = a_inv_qty[i, s]
                    rem = ti.min(qty, q)
                    new_q = q - rem
                    a_inv_qty[i, s] = new_q
                    removed = rem
                    if new_q <= 1e-9:
                        a_inv_cid[i, s] = -1
                        a_inv_qty[i, s] = 0.0
                        a_inv_age[i, s] = 0.0
        return removed

    @ti.func
    def inv_total_qty(i, cid):
        tot = 0.0
        for s in range(INV_SLOTS):
            if a_inv_cid[i, s] == cid:
                tot += a_inv_qty[i, s]
        return tot

    @ti.func
    def inv_sum_qty(i):
        tot = 0.0
        for s in range(INV_SLOTS):
            if a_inv_cid[i, s] >= 0:
                tot += a_inv_qty[i, s]
        return tot

    @ti.func
    def inv_can_store(i, cid):
        can = 0
        for s in range(INV_SLOTS):
            if a_inv_cid[i, s] == cid or a_inv_cid[i, s] < 0 or a_inv_qty[i, s] <= 0.0:
                can = 1
        return can

    @ti.func
    def know_hash_set(subj, kind):
        return k_know.slot_start(subj, kind) // MEM_WAYS

    @ti.func
    def mem_read(i, kind, subj, tick):
        set_idx = know_hash_set(subj, kind)
        start = set_idx * MEM_WAYS
        best = -1
        best_weight = -1.0
        val0 = 0.0
        val1 = 0.0
        for slot in range(start, start + MEM_WAYS):
            if a_m_kind[i, slot] == kind and a_m_subj[i, slot] == subj:
                age = ti.max(0, tick - a_m_stamp[i, slot])
                eff = a_m_conf[i, slot] * ti.exp(-DEFAULT_DECAY * ti.cast(age, ti.f32))
                if eff > best_weight:
                    best = slot
                    best_weight = eff
                    val0 = a_m_val[i, slot, 0]
                    val1 = a_m_val[i, slot, 1]
        found = 1.0 if best >= 0 else 0.0
        conf = best_weight if best >= 0 else 0.0
        return ti.Vector([found, val0, val1, conf])

    @ti.func
    def mem_write(i, kind, subj, val0, val1, val2, conf, tick, src, hops):
        if conf > 0.0:
            set_idx = know_hash_set(subj, kind)
            start = set_idx * MEM_WAYS
            best = -1
            best_weight = -1.0
            for slot in range(start, start + MEM_WAYS):
                if a_m_kind[i, slot] == kind and a_m_subj[i, slot] == subj:
                    if kind != K_PROP or a_m_val[i, slot, 0] == val0:
                        age = ti.max(0, tick - a_m_stamp[i, slot])
                        eff = a_m_conf[i, slot] * ti.exp(-DEFAULT_DECAY * ti.cast(age, ti.f32))
                        if eff > best_weight:
                            best = slot
                            best_weight = eff
            slot_to_write = best
            if slot_to_write < 0 or kind == K_EPISODE:
                slot_to_write = start
                lowest = 1e30
                for candidate in range(start, start + MEM_WAYS):
                    if a_m_kind[i, candidate] == K_EMPTY:
                        slot_to_write = candidate
                        break
                    age = ti.max(0, tick - a_m_stamp[i, candidate])
                    eff = a_m_conf[i, candidate] * ti.exp(-DEFAULT_DECAY * ti.cast(age, ti.f32))
                    if eff < lowest:
                        slot_to_write = candidate
                        lowest = eff
            a_m_kind[i, slot_to_write] = kind
            a_m_subj[i, slot_to_write] = subj
            a_m_val[i, slot_to_write, 0] = val0
            a_m_val[i, slot_to_write, 1] = val1
            a_m_val[i, slot_to_write, 2] = val2
            a_m_conf[i, slot_to_write] = ti.min(1.0, conf)
            a_m_stamp[i, slot_to_write] = tick
            a_m_src[i, slot_to_write] = src
            a_m_hops[i, slot_to_write] = ti.min(127, ti.max(0, hops))

    @ti.func
    def get_base_value(i, cid, tick):
        predicted = ti.Vector([0.0] * PROP_DIM)
        for p in range(PROP_DIM):
            predicted[p] = a_l2_b[i, p]
            for f in range(8):
                predicted[p] += a_l2_w[i, p, f] * feature_field[cid, f]
        p_energy = predicted[P_ENERGY_YIELD]
        p_tox = predicted[P_TOXICITY]
        p_nutr = predicted[P_NUTRITION]
        p_hard = predicted[P_HARDNESS]
        p_stab = predicted[P_STABILITY]
        p_power = predicted[P_POWER]
        p_def = predicted[P_DEFENSE]

        b_prop = mem_read(i, K_PROP, cid, tick)
        if b_prop[0] > 0.5 and b_prop[3] > 0.0:
            prop_idx = ti.cast(b_prop[1], ti.i32)
            v = b_prop[2]
            if prop_idx == P_ENERGY_YIELD: p_energy = v
            elif prop_idx == P_TOXICITY: p_tox = v
            elif prop_idx == P_NUTRITION: p_nutr = v
            elif prop_idx == P_HARDNESS: p_hard = v
            elif prop_idx == P_STABILITY: p_stab = v
            elif prop_idx == P_POWER: p_power = v
            elif prop_idx == P_DEFENSE: p_def = v

        c_energy = ti.max(0.0, p_energy)
        c_tox = ti.max(0.0, p_tox)
        c_nutr = ti.max(0.0, p_nutr)
        c_hard = ti.max(0.0, p_hard)
        c_stab = ti.max(0.0, p_stab)
        c_power = ti.max(0.0, p_power)
        c_def = ti.max(0.0, p_def)

        energy_need = 1.0 + 10.0 / (1.0 + ti.max(0.0, a_energy[i]))
        benefit = (0.1 + c_energy * energy_need + c_nutr + 0.3 * c_hard
                   + 0.2 * c_stab + 0.2 * c_power + 0.2 * c_def)
        base = benefit / (1.0 + c_tox)
        if cid < n_elements:
            base = base / (1.0 + ti.max(0.0, a_sat[i, cid]))
        return base

    @ti.func
    def combat_power(i):
        strength = 0.5 + 1.5 * ti.cast(a_genome[i, G_STRENGTH], ti.f32) / 255.0
        best_weapon = 0.0
        for s in range(INV_SLOTS):
            c = a_inv_cid[i, s]
            q = a_inv_qty[i, s]
            if c >= 0 and q > 0.0:
                p_pow = ti.max(0.0, prop_field[c, P_POWER])
                p_hard = ti.max(0.0, prop_field[c, P_HARDNESS])
                best_weapon = ti.max(best_weapon, p_pow + 0.25 * p_hard)
        return strength * (1.0 + best_weapon)

    @ti.func
    def combat_defense(i):
        strength = 0.5 + 1.5 * ti.cast(a_genome[i, G_STRENGTH], ti.f32) / 255.0
        armor = 0.0
        for s in range(INV_SLOTS):
            c = a_inv_cid[i, s]
            q = a_inv_qty[i, s]
            if c >= 0 and q > 0.0:
                armor = ti.max(armor, ti.max(0.0, prop_field[c, P_DEFENSE]))
        home = 0.25 if a_last_act[i] == A_STORE else 0.0
        return 1.3 * (strength + armor + home)

    @ti.func
    def do_seizure_pair(att, vic, tick, seed):
        if (att != vic and a_alive[att] == 1 and a_alive[vic] == 1 and
                a_x[att] == a_x[vic] and a_y[att] == a_y[vic]):
            power = combat_power(att)
            nominal = 0.5 * ti.max(0.0, base_metab) + 0.1 * power
            before_e = ti.max(0.0, a_energy[att])
            new_e = ti.max(0.0, before_e - nominal)
            a_energy[att] = new_e
            e_cost = before_e - new_e
            ti.atomic_add(st_scalars[0], e_cost)

            if before_e >= nominal:
                # Perceived loot
                b_price = mem_read(att, K_PRICE, a_id[vic], tick)
                perceived = 1.0
                if b_price[0] > 0.5:
                    perceived += ti.min(1.0, ti.max(0.0, b_price[3])) * (ti.max(0.0, b_price[1]) - perceived)
                # Lognormal noise on perceived loot
                u_l1 = ti.max(1e-7, rng.uniform(seed, tick, att, STREAM_LOOT_1))
                u_l2 = rng.uniform(seed, tick, att, STREAM_LOOT_2)
                z_l = ti.sqrt(-2.0 * ti.log(u_l1)) * ti.cos(2.0 * 3.1415926535 * u_l2)
                perceived = perceived * ti.exp(-0.5 * 0.35 * 0.35 + 0.35 * z_l)

                guard = combat_defense(vic)
                vig_vic = (ti.cast(a_genome[vic, G_PERCEPT], ti.f32) + 255.0 - ti.cast(a_genome[vic, G_RISK], ti.f32)) / 510.0
                detect_prob = 0.25 + 0.75 * vig_vic
                detected = rng.uniform(seed, tick, att, STREAM_DETECT) < detect_prob
                if detected:
                    guard = guard * 1.1
                else:
                    guard = guard * 0.9

                vig_att = (ti.cast(a_genome[att, G_PERCEPT], ti.f32) + 255.0 - ti.cast(a_genome[att, G_RISK], ti.f32)) / 510.0
                vis_noise = 0.08 * (1.2 - 0.4 * vig_att)
                u_n1 = ti.max(1e-7, rng.uniform(seed, tick, att, STREAM_NOISE_1))
                u_n2 = rng.uniform(seed, tick, att, STREAM_NOISE_2)
                z_n = ti.sqrt(-2.0 * ti.log(u_n1)) * ti.cos(2.0 * 3.1415926535 * u_n2)
                noisy_power = ti.max(0.0, power + z_n * vis_noise * (power + guard))

                scale = ti.max(0.5, 0.5 * (noisy_power + guard))
                diff = ti.max(-60.0, ti.min(60.0, (guard - noisy_power) / scale))
                win_prob = 1.0 / (1.0 + ti.exp(diff))
                won = 1 if rng.uniform(seed, tick, att, STREAM_COMBAT) < win_prob else 0

                # Knowledge writes
                a_attacked[vic] = a_id[att]
                mem_write(vic, K_DANGER, a_id[att], 1.0, 0.0, 0.0, 1.0, tick, -1, 0)
                b_trust = mem_read(att, K_TRUST, a_id[vic], tick)
                trust = b_trust[1] if b_trust[0] > 0.5 else 0.5
                mem_write(att, K_TRUST, a_id[vic], ti.max(0.0, trust - 0.25), 0.0, 0.0, 1.0, tick, -1, 0)

                # Loot transfer
                if won == 1:
                    fraction = 0.15 + 0.35 * perceived / (1.0 + perceived)
                    carry = 4.0 + 16.0 * ti.cast(a_genome[att, G_CARRY], ti.f32) / 255.0
                    room = ti.max(0.0, carry - inv_sum_qty(att))
                    for slot in range(INV_SLOTS):
                        cid = a_inv_cid[vic, slot]
                        qty = a_inv_qty[vic, slot]
                        if cid >= 0 and qty > 0.0 and room > 0.0:
                            if inv_can_store(att, cid) == 1:
                                age = a_inv_age[vic, slot]
                                to_move = ti.min(qty * fraction, room)
                                moved = inv_remove(vic, cid, to_move)
                                stored = inv_add(att, cid, moved, age)
                                if stored < moved:
                                    inv_add(vic, cid, moved - stored, age)
                                room -= stored

                # Damage & fatalities
                d_att = rng.uniform(seed, tick, att, STREAM_DMG_ATT)
                d_vic = rng.uniform(seed, tick, att, STREAM_DMG_VIC)
                dmg_att = (d_att * (0.07 - 0.01) + 0.01) if won == 1 else (d_att * (0.18 - 0.04) + 0.04)
                dmg_vic = (d_vic * (0.22 - 0.04) + 0.04) if won == 1 else (d_vic * (0.06 - 0.01) + 0.01)

                a_health[att] = ti.max(0.0, a_health[att] - dmg_att)
                a_health[vic] = ti.max(0.0, a_health[vic] - dmg_vic)

                f_att = rng.uniform(seed, tick, att, STREAM_FATAL_ATT)
                f_vic = rng.uniform(seed, tick, att, STREAM_FATAL_VIC)
                att_dead = (a_health[att] <= 0.0) or (f_att < 0.008)
                vic_dead = (a_health[vic] <= 0.0) or ((won == 1) and (f_vic < 0.05))

                cell = a_y[att] * width + a_x[att]

                if att_dead:
                    a_alive[att] = 0
                    a_health[att] = 0.0
                    ti.atomic_add(st_scalars[0], ti.max(0.0, a_energy[att]))
                    a_energy[att] = 0.0
                    ti.atomic_add(st_counters[2], 1)
                    ti.atomic_add(a_kills[vic], 1)
                    ti.atomic_add(st_counters[3], 1)
                    for s in range(INV_SLOTS):
                        c = a_inv_cid[att, s]
                        q = a_inv_qty[att, s]
                        if c >= 0 and q > 0.0:
                            emit_waste(cell, c, q)
                            ti.atomic_add(st_scalars[1], q * mass_field[c])
                            a_inv_cid[att, s] = -1
                            a_inv_qty[att, s] = 0.0
                            a_inv_age[att, s] = 0.0

                if vic_dead:
                    a_alive[vic] = 0
                    a_health[vic] = 0.0
                    ti.atomic_add(st_scalars[0], ti.max(0.0, a_energy[vic]))
                    a_energy[vic] = 0.0
                    ti.atomic_add(st_counters[2], 1)
                    ti.atomic_add(a_kills[att], 1)
                    ti.atomic_add(st_counters[3], 1)
                    for s in range(INV_SLOTS):
                        c = a_inv_cid[vic, s]
                        q = a_inv_qty[vic, s]
                        if c >= 0 and q > 0.0:
                            emit_waste(cell, c, q)
                            ti.atomic_add(st_scalars[1], q * mass_field[c])
                            a_inv_cid[vic, s] = -1
                            a_inv_qty[vic, s] = 0.0
                            a_inv_age[vic, s] = 0.0

    @ti.func
    def row_total_qty(cids, qtys, cid):
        tot = 0.0
        for s in ti.static(range(INV_SLOTS)):
            if cids[s] == cid:
                tot += qtys[s]
        return tot

    @ti.func
    def try_barter_pair(i, j, tick):
        traded = 0
        # Cache both rows locally once. No writes happen before the first
        # accepted trade, so totals from locals are bit-identical to the
        # per-pair device scans; the reference path keeps the scans.
        row_cid_i = ti.Vector.zero(ti.i32, INV_SLOTS)
        row_qty_i = ti.Vector.zero(ti.f32, INV_SLOTS)
        row_cid_j = ti.Vector.zero(ti.i32, INV_SLOTS)
        row_qty_j = ti.Vector.zero(ti.f32, INV_SLOTS)
        if ti.static(optimized):
            for s in ti.static(range(INV_SLOTS)):
                row_cid_i[s] = a_inv_cid[i, s]
                row_qty_i[s] = a_inv_qty[i, s]
                row_cid_j[s] = a_inv_cid[j, s]
                row_qty_j[s] = a_inv_qty[j, s]
        # No state changes before the first accepted trade. Cache subjective
        # values lazily so repeated slot pairs do not repeat the L2 dot products.
        cached_j = ti.Vector.zero(ti.i32, INV_SLOTS)
        value_i_j = ti.Vector.zero(ti.f32, INV_SLOTS)
        value_j_j = ti.Vector.zero(ti.f32, INV_SLOTS)
        g_time_i = 0.0
        g_time_j = 0.0
        g_risk_i = 0.0
        g_risk_j = 0.0
        if ti.static(optimized):
            # Genome never changes during barter: hoist per-pair constants.
            g_time_i = ti.cast(a_genome[i, G_TIMEPREF], ti.f32) / 255.0
            g_time_j = ti.cast(a_genome[j, G_TIMEPREF], ti.f32) / 255.0
            g_risk_i = ti.cast(a_genome[i, G_RISK], ti.f32) / 255.0
            g_risk_j = ti.cast(a_genome[j, G_RISK], ti.f32) / 255.0
        for s_i in range(INV_SLOTS):
            if traded == 1:
                break
            c1 = a_inv_cid[i, s_i]
            q1_have = a_inv_qty[i, s_i]
            cached_i = 0
            value_i_i = 0.0
            value_j_i = 0.0
            if c1 >= 0 and q1_have > 0.0:
                for s_j in range(INV_SLOTS):
                    if traded == 1:
                        break
                    c2 = a_inv_cid[j, s_j]
                    q2_have = a_inv_qty[j, s_j]
                    if c2 >= 0 and q2_have > 0.0 and c1 != c2:
                        base_i_c1 = 0.0
                        base_i_c2 = 0.0
                        base_j_c1 = 0.0
                        base_j_c2 = 0.0
                        if ti.static(optimized):
                            if cached_i == 0:
                                value_i_i = get_base_value(i, c1, tick)
                                value_j_i = get_base_value(j, c1, tick)
                                cached_i = 1
                            if cached_j[s_j] == 0:
                                value_i_j[s_j] = get_base_value(i, c2, tick)
                                value_j_j[s_j] = get_base_value(j, c2, tick)
                                cached_j[s_j] = 1
                            base_i_c1 = value_i_i
                            base_j_c1 = value_j_i
                            base_i_c2 = value_i_j[s_j]
                            base_j_c2 = value_j_j[s_j]
                        else:
                            base_i_c1 = get_base_value(i, c1, tick)
                            base_i_c2 = get_base_value(i, c2, tick)
                            base_j_c1 = get_base_value(j, c1, tick)
                            base_j_c2 = get_base_value(j, c2, tick)

                        marginal_i_c1 = base_i_c1 / (1.0 + q1_have / 4.0)
                        tot_i_c2 = 0.0
                        tot_j_c1 = 0.0
                        if ti.static(optimized):
                            tot_i_c2 = row_total_qty(row_cid_i, row_qty_i, c2)
                            tot_j_c1 = row_total_qty(row_cid_j, row_qty_j, c1)
                        else:
                            tot_i_c2 = inv_total_qty(i, c2)
                            tot_j_c1 = inv_total_qty(j, c1)
                        marginal_i_c2 = base_i_c2 / (1.0 + tot_i_c2 / 4.0)
                        marginal_j_c1 = base_j_c1 / (1.0 + tot_j_c1 / 4.0)
                        marginal_j_c2 = base_j_c2 / (1.0 + q2_have / 4.0)

                        disc_i = 0.0
                        disc_j = 0.0
                        spread_i = 0.0
                        spread_j = 0.0
                        if ti.static(optimized):
                            disc_i = 0.80 + 0.19 * g_time_i
                            disc_j = 0.80 + 0.19 * g_time_j
                            spread_i = 0.05 + 0.20 * (1.0 - g_risk_i)
                            spread_j = 0.05 + 0.20 * (1.0 - g_risk_j)
                        else:
                            disc_i = 0.80 + 0.19 * ti.cast(a_genome[i, G_TIMEPREF], ti.f32) / 255.0
                            disc_j = 0.80 + 0.19 * ti.cast(a_genome[j, G_TIMEPREF], ti.f32) / 255.0
                            spread_i = 0.05 + 0.20 * (1.0 - ti.cast(a_genome[i, G_RISK], ti.f32) / 255.0)
                            spread_j = 0.05 + 0.20 * (1.0 - ti.cast(a_genome[j, G_RISK], ti.f32) / 255.0)

                        asks_i_c1 = (marginal_i_c1 / disc_i) * (1.0 + spread_i)
                        bids_i_c2 = marginal_i_c2 * disc_i * (1.0 - spread_i)
                        bids_j_c1 = marginal_j_c1 * disc_j * (1.0 - spread_j)
                        asks_j_c2 = (marginal_j_c2 / disc_j) * (1.0 + spread_j)

                        if bids_i_c2 > 0.0 and asks_j_c2 > 0.0:
                            low = asks_i_c1 / bids_i_c2
                            high = bids_j_c1 / asks_j_c2
                            if 0.0 < low and low < high:
                                ratio = ti.sqrt(low * high)
                                max_q1 = ti.min(q1_have, q2_have / ratio)

                                fraction = 1.0
                                for _ in range(10):
                                    if traded == 0:
                                        q1 = ti.min(q1_have, max_q1 * fraction)
                                        q2 = ti.min(q2_have, q1 * ratio)
                                        if ti.min(q1, q2) > 1e-8:
                                            can_i = inv_can_store(i, c2)
                                            if can_i == 0 and q1 >= q1_have - 1e-9:
                                                can_i = 1
                                            can_j = inv_can_store(j, c1)
                                            if can_j == 0 and q2 >= q2_have - 1e-9:
                                                can_j = 1

                                            if can_i == 1 and can_j == 1:
                                                before_q1_i = q1_have
                                                before_q2_i = tot_i_c2
                                                before_q1_j = tot_j_c1
                                                before_q2_j = q2_have

                                                gain_i = (base_i_c2 * 4.0 * ti.log(1.0 + q2 / (4.0 + before_q2_i))
                                                          + base_i_c1 * 4.0 * ti.log(1.0 - q1 / (4.0 + before_q1_i)))
                                                gain_j = (base_j_c1 * 4.0 * ti.log(1.0 + q1 / (4.0 + before_q1_j))
                                                          + base_j_c2 * 4.0 * ti.log(1.0 - q2 / (4.0 + before_q2_j)))

                                                if gain_i > 1e-10 and gain_j > 1e-10:
                                                    age_i = a_inv_age[i, s_i]
                                                    age_j = a_inv_age[j, s_j]
                                                    inv_remove(i, c1, q1)
                                                    inv_remove(j, c2, q2)
                                                    inv_add(i, c2, q2, age_j)
                                                    inv_add(j, c1, q1, age_i)

                                                    mem_write(i, K_PRICE, c1, ti.cast(c2, ti.f32), q2 / q1, 0.0, 1.0, tick, -1, 0)
                                                    mem_write(j, K_PRICE, c2, ti.cast(c1, ti.f32), q1 / q2, 0.0, 1.0, tick, -1, 0)

                                                    b_t_i = mem_read(i, K_TRUST, a_id[j], tick)
                                                    t_i = b_t_i[1] if b_t_i[0] > 0.5 else ti.cast(a_genome[i, G_TRUST], ti.f32) / 255.0
                                                    mem_write(i, K_TRUST, a_id[j], ti.min(1.0, t_i + 0.05), 0.0, 0.0, 1.0, tick, -1, 0)

                                                    b_t_j = mem_read(j, K_TRUST, a_id[i], tick)
                                                    t_j = b_t_j[1] if b_t_j[0] > 0.5 else ti.cast(a_genome[j, G_TRUST], ti.f32) / 255.0
                                                    mem_write(j, K_TRUST, a_id[i], ti.min(1.0, t_j + 0.05), 0.0, 0.0, 1.0, tick, -1, 0)

                                                    ti.atomic_add(st_counters[4], 1)
                                                    traded = 1
                                        fraction *= 0.5
        return traded

    # ---------------- Taichi Kernels ----------------

    @ti.kernel
    def reset_seizure():
        for i in range(n_cap):
            victim_claimed[i] = 0

    @ti.kernel
    def reset_barter():
        for i in range(n_cap):
            agent_traded[i] = 0

    @ti.kernel
    def k_reset_flags():
        # Fused reset: one pass over n_cap instead of two.
        for i in range(n_cap):
            victim_claimed[i] = 0
            agent_traded[i] = 0

    @ti.kernel
    def k_spoil_table(dt: ti.f32):
        # One exp per compound (max_c entries, typically 256) instead of one
        # per agent slot. Bit-identical inputs to ti.exp, so rem matches.
        for c in range(max_c):
            s = ti.max(0.0, prop_field[c, P_STABILITY])
            spoil_decay[c] = ti.exp(-0.01 * dt / (0.1 + s))

    @ti.kernel
    def k_seize_pair(att: ti.i32, vic: ti.i32, tick: ti.i32, seed: ti.i32):
        do_seizure_pair(att, vic, tick, seed)

    @ti.kernel
    def k_seize_targeted(n_att: ti.i32, vic: ti.i32, tick: ti.i32, seed: ti.i32):
        for idx in range(n_att):
            att = idx + 1
            if a_alive[att] == 1:
                claimed = ti.atomic_add(victim_claimed[vic], 1)
                if claimed == 0:
                    do_seizure_pair(att, vic, tick, seed)

    @ti.kernel
    def k_seize_all(tick: ti.i32, seed: ti.i32):
        ti.loop_config(block_dim=_BLOCK)
        for cell_owner in range(n_cells):
            for occupant in range(st_cell_start[cell_owner], st_cell_start[cell_owner + 1]):
                att = st_cell_agents[occupant]
                if a_alive[att] == 1 and a_last_act[att] == A_SEIZE:
                    c = a_y[att] * width + a_x[att]
                    start = st_cell_start[c]
                    end = st_cell_start[c + 1]
                    count = end - start
                    if count > 1:
                        offset = rng.randint(seed, tick, att, STREAM_VICTIM_PICK, count - 1)
                        vic = -1
                        for step in range(1, count):
                            p = start + (step + offset) % count
                            cand = st_cell_agents[p]
                            if cand != att and a_alive[cand] == 1:
                                vic = cand
                                break
                        if vic >= 0:
                            claimed = ti.atomic_add(victim_claimed[vic], 1)
                            if claimed == 0:
                                do_seizure_pair(att, vic, tick, seed)

    @ti.kernel
    def k_spoil_all(dt: ti.f32):
        ti.loop_config(block_dim=_BLOCK)
        # One owner per cell: emit_waste is a compound row transaction.
        for cell_owner in range(n_cells):
            for occupant in range(st_cell_start[cell_owner], st_cell_start[cell_owner + 1]):
                i = st_cell_agents[occupant]
                if a_alive[i] == 1:
                    for s in range(INV_SLOTS):
                        cid = a_inv_cid[i, s]
                        qty = a_inv_qty[i, s]
                        if cid >= 0 and qty > 0.0:
                            stability = ti.max(0.0, prop_field[cid, P_STABILITY])
                            decay = ti.exp(-0.01 * dt / (0.1 + stability))
                            rem = qty * decay
                            if rem <= 1e-9:
                                rem = 0.0
                            if rem == 0.0:
                                a_inv_cid[i, s] = -1
                                a_inv_qty[i, s] = 0.0
                                a_inv_age[i, s] = 0.0
                            else:
                                a_inv_qty[i, s] = rem
                                a_inv_age[i, s] += dt
                            lost = qty - a_inv_qty[i, s]
                            if lost > 0.0:
                                cell = a_y[i] * width + a_x[i]
                                emit_waste(cell, cid, lost)
                                ti.atomic_add(st_scalars[1], lost * mass_field[cid])

    @ti.kernel
    def k_spoil_mask(dt: ti.f32):
        ti.loop_config(block_dim=_BLOCK)
        # One owner per cell: emit_waste is a compound row transaction.
        for cell_owner in range(n_cells):
            for occupant in range(st_cell_start[cell_owner], st_cell_start[cell_owner + 1]):
                i = st_cell_agents[occupant]
                if a_alive[i] == 1 and spoil_mask[i] == 1:
                    for s in range(INV_SLOTS):
                        cid = a_inv_cid[i, s]
                        qty = a_inv_qty[i, s]
                        if cid >= 0 and qty > 0.0:
                            stability = ti.max(0.0, prop_field[cid, P_STABILITY])
                            decay = ti.exp(-0.01 * dt / (0.1 + stability))
                            rem = qty * decay
                            if rem <= 1e-9:
                                rem = 0.0
                            if rem == 0.0:
                                a_inv_cid[i, s] = -1
                                a_inv_qty[i, s] = 0.0
                                a_inv_age[i, s] = 0.0
                            else:
                                a_inv_qty[i, s] = rem
                                a_inv_age[i, s] += dt
                            lost = qty - a_inv_qty[i, s]
                            if lost > 0.0:
                                cell = a_y[i] * width + a_x[i]
                                emit_waste(cell, cid, lost)
                                ti.atomic_add(st_scalars[1], lost * mass_field[cid])

    @ti.kernel
    def k_spoil_all_fast(dt: ti.f32):
        # LUT variant of k_spoil_all for dt baked into spoil_decay by
        # k_spoil_table. One owner per cell (same emit constraint).
        ti.loop_config(block_dim=_BLOCK)
        for cell_owner in range(n_cells):
            for occupant in range(st_cell_start[cell_owner], st_cell_start[cell_owner + 1]):
                i = st_cell_agents[occupant]
                if a_alive[i] == 1:
                    for s in range(INV_SLOTS):
                        cid = a_inv_cid[i, s]
                        qty = a_inv_qty[i, s]
                        if cid >= 0 and qty > 0.0:
                            rem = qty * spoil_decay[cid]
                            if rem <= 1e-9:
                                rem = 0.0
                            if rem == 0.0:
                                a_inv_cid[i, s] = -1
                                a_inv_qty[i, s] = 0.0
                                a_inv_age[i, s] = 0.0
                            else:
                                a_inv_qty[i, s] = rem
                                a_inv_age[i, s] += dt
                            lost = qty - a_inv_qty[i, s]
                            if lost > 0.0:
                                cell = a_y[i] * width + a_x[i]
                                emit_waste(cell, cid, lost)
                                ti.atomic_add(st_scalars[1], lost * mass_field[cid])

    @ti.kernel
    def k_spoil_mask_fast(dt: ti.f32):
        # LUT variant of k_spoil_mask (dt baked into spoil_decay).
        ti.loop_config(block_dim=_BLOCK)
        for cell_owner in range(n_cells):
            for occupant in range(st_cell_start[cell_owner], st_cell_start[cell_owner + 1]):
                i = st_cell_agents[occupant]
                if a_alive[i] == 1 and spoil_mask[i] == 1:
                    for s in range(INV_SLOTS):
                        cid = a_inv_cid[i, s]
                        qty = a_inv_qty[i, s]
                        if cid >= 0 and qty > 0.0:
                            rem = qty * spoil_decay[cid]
                            if rem <= 1e-9:
                                rem = 0.0
                            if rem == 0.0:
                                a_inv_cid[i, s] = -1
                                a_inv_qty[i, s] = 0.0
                                a_inv_age[i, s] = 0.0
                            else:
                                a_inv_qty[i, s] = rem
                                a_inv_age[i, s] += dt
                            lost = qty - a_inv_qty[i, s]
                            if lost > 0.0:
                                cell = a_y[i] * width + a_x[i]
                                emit_waste(cell, cid, lost)
                                ti.atomic_add(st_scalars[1], lost * mass_field[cid])

    @ti.kernel
    def k_barter_pair(i: ti.i32, j: ti.i32, tick: ti.i32):
        try_barter_pair(i, j, tick)

    @ti.kernel
    def k_barter_all(tick: ti.i32, seed: ti.i32):
        ti.loop_config(block_dim=_BLOCK)
        for cell in range(n_cells):
            start = st_cell_start[cell]
            end = st_cell_start[cell + 1]
            count = end - start
            if count >= 2:
                for p in range(start, end):
                    i = st_cell_agents[p]
                    if a_alive[i] == 1 and agent_traded[i] == 0:
                        act_i = a_last_act[i]
                        if act_i == A_OFFER or act_i == A_ACCEPT:
                            offset = rng.randint(seed, tick, i, STREAM_BARTER_MATCH, count)
                            for step in range(1, count):
                                q = start + (step + offset) % count
                                j = st_cell_agents[q]
                                if j != i and a_alive[j] == 1 and agent_traded[j] == 0:
                                    act_j = a_last_act[j]
                                    if (act_i == A_OFFER and (act_j == A_OFFER or act_j == A_ACCEPT)) or \
                                       (act_j == A_OFFER and (act_i == A_OFFER or act_i == A_ACCEPT)):
                                        if try_barter_pair(i, j, tick) == 1:
                                            agent_traded[i] = 1
                                            agent_traded[j] = 1
                                            break

    @ti.kernel
    def k_bin_count():
        ti.loop_config(block_dim=_BLOCK)
        for c in range(n_cells):
            cell_counts[c] = 0
        for i in range(n_cap):
            if a_alive[i] == 1:
                c = a_y[i] * width + a_x[i]
                ti.atomic_add(cell_counts[c], 1)

    @ti.kernel
    def k_bin_collect():
        ti.loop_config(block_dim=_BLOCK)
        for i in range(n_cap):
            if a_alive[i] == 1:
                c = a_y[i] * width + a_x[i]
                pos = ti.atomic_add(cell_offsets[c], 1)
                st_cell_agents[pos] = i

    @ti.kernel
    def k_bin_prefix():
        for _ in range(1):
            st_cell_start[0] = 0
            for c in range(n_cells):
                st_cell_start[c + 1] = st_cell_start[c] + cell_counts[c]
                cell_offsets[c] = st_cell_start[c]

    # Python Social runner class
    class Social:
        def __init__(self):
            self.st = st
            self.cfg = cfg
            self.prop = prop_field
            self.mass = mass_field
            self.victim_claimed = victim_claimed

        def step_device(self, tick, seed):
            """Current-position bins supplied by integrator; no host reads."""
            if optimized:
                k_reset_flags()
                k_barter_all(int(tick), int(seed))
                k_seize_all(int(tick), int(seed))
                k_spoil_table(1.0)
                k_spoil_all_fast(1.0)
            else:
                reset_barter()
                k_barter_all(int(tick), int(seed))
                reset_seizure()
                k_seize_all(int(tick), int(seed))
                k_spoil_all(1.0)

        def bin_cells(self):
            """Bin alive agents by cell into st_cell_start and st_cell_agents."""
            k_bin_count()
            k_bin_prefix()
            k_bin_collect()

        def spoil(self, idx=None, dt=1.0):
            """Stability-driven decay returning waste to the cell via emit."""
            if not np.isfinite(dt) or dt < 0:
                raise ValueError("dt must be finite and nonnegative")
            if dt == 0:
                return
            self.bin_cells()
            if optimized:
                k_spoil_table(float(dt))
                if idx is None:
                    k_spoil_all_fast(float(dt))
                else:
                    indices = np.asarray(idx)
                    mask = np.zeros(n_cap, dtype=np.int32)
                    if indices.dtype == np.bool_:
                        mask[indices] = 1
                    else:
                        mask[indices.astype(np.intp)] = 1
                    spoil_mask.from_numpy(mask)
                    k_spoil_mask_fast(float(dt))
            elif idx is None:
                k_spoil_all(float(dt))
            else:
                indices = np.asarray(idx)
                mask = np.zeros(n_cap, dtype=np.int32)
                if indices.dtype == np.bool_:
                    mask[indices] = 1
                else:
                    mask[indices.astype(np.intp)] = 1
                spoil_mask.from_numpy(mask)
                k_spoil_mask(float(dt))

        def seize(self, att=None, vic=None, tick=None):
            """Resolve seizure attacks. If att and vic are given, resolves that pair."""
            t = st_tick[None] if tick is None else int(tick)
            s = st_seed[None]
            if att is not None and vic is not None:
                k_seize_pair(int(att), int(vic), t, s)
            else:
                self.bin_cells()
                reset_seizure()
                k_seize_all(t, s)

        def seize_targeted(self, n_att, vic, tick=None):
            """Evaluate n_att attackers (indices 1..n_att) all targeting vic simultaneously."""
            t = st_tick[None] if tick is None else int(tick)
            s = st_seed[None]
            reset_seizure()
            k_seize_targeted(int(n_att), int(vic), t, s)

        def market(self, offerers=None, acceptors=None, tick=None):
            """Barter clearing per cell."""
            t = st_tick[None] if tick is None else int(tick)
            s = st_seed[None]
            if offerers is not None and acceptors is not None and len(offerers) == 1 and len(acceptors) == 1:
                k_barter_pair(int(offerers[0]), int(acceptors[0]), t)
            else:
                reset_barter()
                k_barter_all(t, s)

        def clear_cell(self, offerers=None, acceptors=None, tick=None):
            """Alias for market clearing."""
            self.market(offerers=offerers, acceptors=acceptors, tick=tick)

        def step(self, tick=None):
            """Full interactions step in simulation resolution order: market -> seize -> spoil."""
            t = st_tick[None] if tick is None else int(tick)
            self.bin_cells()
            if optimized:
                # Combat only removes occupants; neither it nor barter moves
                # agents. Dead bin entries are filtered by each consumer.
                s = st_seed[None]
                k_reset_flags()
                k_barter_all(t, s)
                k_seize_all(t, s)
                k_spoil_table(1.0)
                k_spoil_all_fast(1.0)
            else:
                self.market(tick=t)
                self.seize(tick=t)
                self.spoil(dt=1.0)

    return Social()
