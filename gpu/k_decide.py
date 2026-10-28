"""Agent decision and action resolution kernels (Taichi CPU/Vulkan). Card G3.

Port of thermobox/sim.py decision logic (_choose) and action resolution
(move, harvest, consume, rest, store) for GpuState on Taichi.
"""
import numpy as np
import taichi as ti
from gpu import rng
from gpu.k_know import slot_start
from thermobox.contracts import (
    A_IDLE, A_MOVE, A_HARVEST, A_REACT, A_OFFER, A_ACCEPT, A_STORE, A_CONSUME,
    A_INVEST, A_EXPLORE, A_SEIZE, A_IMITATE, A_REST, A_MATE, A_TELL, N_ACTIONS,
    K_EMPTY, K_EPISODE, K_CLASS, K_PROP, K_PLACE, K_TRUST, K_DANGER, K_PRICE, K_RECIPE, N_KINDS,
    P_ENERGY_YIELD, P_TOXICITY, P_NUTRITION, P_DENSITY, P_HARDNESS, P_STABILITY,
    P_THRESHOLD, P_RETENTION, P_POWER, P_DEFENSE, PROP_DIM,
    G_ASSIM, G_PERCEPT, G_MEMCAP, G_LEARN, G_TIMEPREF, G_RISK, G_TRUST, G_AGGR,
    G_STRENGTH, G_FECUND, G_METAB, G_SPEED, G_TOXRES, G_CARRY, G_SOCIAL, G_LONGEV, N_GENES,
    MEM_SLOTS, MEM_WAYS, MEM_SETS, INV_SLOTS
)


# ---------------------------------------------------------------------------
# Knowledge 4-way slot read helper
# ---------------------------------------------------------------------------

@ti.func
def slot_read(m_kind, m_subj, m_val, m_conf, m_stamp,
              i: ti.i32, kind: ti.i32, subj: ti.i32, prop: ti.f32, tick: ti.i32, decay: ti.f32, check_prop: ti.i32):
    """Read the strongest belief in the 4-way set with lazy exponential decay."""
    start = slot_start(subj, kind)
    best_slot = -1
    best_conf = -1.0
    v0 = 0.0
    v1 = 0.0
    v2 = 0.0
    for way in range(4):
        slot = start + way
        if m_kind[i, slot] == kind and m_subj[i, slot] == subj:
            if check_prop == 0 or m_val[i, slot, 0] == prop:
                age = ti.max(0, tick - m_stamp[i, slot])
                eff = m_conf[i, slot] * ti.exp(-decay * ti.cast(age, ti.f32))
                if eff > best_conf:
                    best_conf = eff
                    best_slot = slot
                    v0 = m_val[i, slot, 0]
                    v1 = m_val[i, slot, 1]
                    v2 = m_val[i, slot, 2]
    if best_slot < 0:
        best_conf = 0.0
    return best_slot, best_conf, v0, v1, v2


# ---------------------------------------------------------------------------
# Inventory helpers on inv_cid, inv_qty, inv_age
# ---------------------------------------------------------------------------

@ti.func
def inv_add(inv_cid, inv_qty, inv_age, i: ti.i32, cid: ti.i32, qty: ti.f32, age: ti.f32) -> ti.f32:
    """Add up to qty of cid to agent i. Returns stored qty (0 if no free slot)."""
    stored = 0.0
    if qty > 0.0 and cid >= 0:
        hit_slot = -1
        free_slot = -1
        for s in range(8):
            c = inv_cid[i, s]
            if c == cid and hit_slot < 0:
                hit_slot = s
            elif c < 0 and free_slot < 0:
                free_slot = s
        if hit_slot >= 0:
            q0 = inv_qty[i, hit_slot]
            inv_age[i, hit_slot] = (inv_age[i, hit_slot] * q0 + age * qty) / (q0 + qty)
            inv_qty[i, hit_slot] = q0 + qty
            stored = qty
        elif free_slot >= 0:
            inv_cid[i, free_slot] = cid
            inv_qty[i, free_slot] = qty
            inv_age[i, free_slot] = age
            stored = qty
    return stored


@ti.func
def inv_remove(inv_cid, inv_qty, inv_age, i: ti.i32, cid: ti.i32, qty: ti.f32) -> ti.f32:
    """Remove up to qty of cid from agent i. Returns removed qty."""
    removed = 0.0
    if qty > 0.0 and cid >= 0:
        hit_slot = -1
        for s in range(8):
            if inv_cid[i, s] == cid and hit_slot < 0:
                hit_slot = s
        if hit_slot >= 0:
            curr_q = inv_qty[i, hit_slot]
            q = ti.min(qty, curr_q)
            rem = curr_q - q
            inv_qty[i, hit_slot] = rem
            if rem <= 1e-9:
                inv_cid[i, hit_slot] = -1
                inv_qty[i, hit_slot] = 0.0
                inv_age[i, hit_slot] = 0.0
            removed = q
    return removed


@ti.func
def inv_total_qty(inv_cid, inv_qty, i: ti.i32, cid: ti.i32) -> ti.f32:
    total = 0.0
    for s in range(8):
        if inv_cid[i, s] == cid:
            total += inv_qty[i, s]
    return total


@ti.func
def inv_sum_qty(inv_cid, inv_qty, i: ti.i32) -> ti.f32:
    total = 0.0
    for s in range(8):
        if inv_cid[i, s] >= 0:
            total += inv_qty[i, s]
    return total


@ti.func
def inv_minerals_qty(inv_cid, inv_qty, i: ti.i32, n_elements: ti.i32) -> ti.f32:
    total = 0.0
    for s in range(8):
        c = inv_cid[i, s]
        if c >= 0 and c < n_elements:
            total += inv_qty[i, s]
    return total


# ---------------------------------------------------------------------------
# Ecology harvest and emit funcs (thread-safe, bounded atomic)
# ---------------------------------------------------------------------------

@ti.func
def ecology_harvest(cells_stock, cell: ti.i32, elem: ti.i32, amount: ti.f32) -> ti.f32:
    actual = 0.0
    if amount > 0.0:
        old = ti.atomic_sub(cells_stock[cell, elem], amount)
        if old >= amount:
            actual = amount
        elif old > 0.0:
            actual = old
            ti.atomic_add(cells_stock[cell, elem], amount - old)
        else:
            ti.atomic_add(cells_stock[cell, elem], amount)
            actual = 0.0
    return actual


@ti.func
def ecology_harvest_bio(cells_bio, cell: ti.i32, kind: ti.i32, amount: ti.f32) -> ti.f32:
    actual = 0.0
    if amount > 0.0:
        old = ti.atomic_sub(cells_bio[cell, kind], amount)
        if old >= amount:
            actual = amount
        elif old > 0.0:
            actual = old
            ti.atomic_add(cells_bio[cell, kind], amount - old)
        else:
            ti.atomic_add(cells_bio[cell, kind], amount)
            actual = 0.0
    return actual


@ti.func
def ecology_emit(cells_stock, cell: ti.i32, elem: ti.i32, amount: ti.f32):
    if amount > 0.0:
        ti.atomic_add(cells_stock[cell, elem], amount)


@ti.func
def sample_gumbel(seed: ti.i32, tick: ti.i32, i: ti.i32, stream: ti.i32) -> ti.f32:
    u = rng.uniform(seed, tick, i, stream)
    u_clamped = ti.max(1e-7, ti.min(1.0 - 1e-7, u))
    return -ti.log(-ti.log(u_clamped))


# ---------------------------------------------------------------------------
# Build decide + move module
# ---------------------------------------------------------------------------

class DecideKernel:
    def __init__(self, st, cfg, max_compounds=64, decide_period=4):
        self.st = st
        self.cfg = cfg
        self.n_cap = st.n_cap
        self.n_elements = cfg.n_elements
        self.decide_period = max(1, int(decide_period))
        self.max_compounds = max_compounds

        # Property tables on device
        self.features = ti.field(ti.f32, shape=(max_compounds, 8))
        self.exergy = ti.field(ti.f32, shape=(max_compounds,))
        self.atom_counts = ti.field(ti.f32, shape=(max_compounds, cfg.n_elements))
        self.bio_cids = ti.field(ti.i32, shape=(2,))

        # Action intent buffers on device (no copy to host in hot path)
        self.intent_dir = ti.Vector.field(2, ti.i32, shape=(st.n_cap,))
        self.intent_target_kind = ti.field(ti.i32, shape=(st.n_cap,)) # 0: elem, 1: bio
        self.intent_target_id = ti.field(ti.i32, shape=(st.n_cap,))
        self.intent_qty = ti.field(ti.f32, shape=(st.n_cap,))
        self.utilities = ti.field(ti.f32, shape=(st.n_cap, N_ACTIONS))
        self.action_counts = ti.field(ti.i32, shape=(N_ACTIONS,))
        self.observed_cid = ti.field(ti.i32, shape=(st.n_cap,))

    def upload_tables(self, chem=None, eco=None, **tables):
        if chem is not None:
            n_c = chem.n_compounds
            feats = np.zeros(self.features.shape, dtype=np.float32)
            ex = np.zeros(self.exergy.shape, dtype=np.float32)
            at = np.zeros(self.atom_counts.shape, dtype=np.float32)
            for c in range(min(n_c, self.max_compounds)):
                feats[c] = chem.features(c)
                ex[c] = chem.exergy_value(c)
                counts = np.bincount(chem.graph(c)[0], minlength=self.cfg.n_elements)
                at[c, :len(counts)] = counts[:self.cfg.n_elements]
            self.features.from_numpy(feats)
            self.exergy.from_numpy(ex)
            self.atom_counts.from_numpy(at)

        if "features" in tables:
            arr = np.zeros(self.features.shape, dtype=np.float32)
            f_in = np.asarray(tables["features"], dtype=np.float32)
            arr[:min(len(f_in), self.max_compounds)] = f_in[:self.max_compounds]
            self.features.from_numpy(arr)
        if "exergy" in tables:
            arr = np.zeros(self.exergy.shape, dtype=np.float32)
            e_in = np.asarray(tables["exergy"], dtype=np.float32)
            arr[:min(len(e_in), self.max_compounds)] = e_in[:self.max_compounds]
            self.exergy.from_numpy(arr)
        if "atom_counts" in tables:
            arr = np.zeros(self.atom_counts.shape, dtype=np.float32)
            a_in = np.asarray(tables["atom_counts"], dtype=np.float32)
            arr[:min(len(a_in), self.max_compounds)] = a_in[:self.max_compounds]
            self.atom_counts.from_numpy(arr)

        if eco is not None:
            bio_arr = np.asarray(eco.bio_cids, dtype=np.int32)
            self.bio_cids.from_numpy(bio_arr[:2])
        elif "bio_cids" in tables:
            bio_arr = np.asarray(tables["bio_cids"], dtype=np.int32)
            self.bio_cids.from_numpy(bio_arr[:2])
        elif "food_cid" in tables:
            fc = int(tables["food_cid"])
            self.bio_cids.from_numpy(np.array([fc, fc], dtype=np.int32))


def build(st, cfg, **tables) -> DecideKernel:
    """Build decide and action resolution kernels closed over device fields."""
    tables_copy = dict(tables)
    chem = tables_copy.pop("chem", None)
    eco = tables_copy.pop("eco", None)
    max_c = tables_copy.pop("max_compounds", 64)
    if chem is not None:
        max_c = max(max_c, chem.n_compounds + 32)
    decide_period = tables_copy.pop("decide_period", getattr(cfg, "decide_period", 4))

    obj = DecideKernel(st, cfg, max_compounds=max_c, decide_period=decide_period)
    obj.upload_tables(chem=chem, eco=eco, **tables_copy)

    # Local closures over device fields
    n_cap = st.n_cap
    width = cfg.width
    height = cfg.height
    n_elements = cfg.n_elements
    base_metab = cfg.base_metab
    period = obj.decide_period
    integrated_cadence = bool(tables.get("integrated_cadence", False))

    st_agents_alive = st.agents["alive"]
    st_agents_id = st.agents["id"]
    st_agents_x = st.agents["x"]
    st_agents_y = st.agents["y"]
    st_agents_energy = st.agents["energy"]
    st_agents_health = st.agents["health"]
    st_agents_genome = st.agents["genome"]
    st_agents_inv_cid = st.agents["inv_cid"]
    st_agents_inv_qty = st.agents["inv_qty"]
    st_agents_inv_age = st.agents["inv_age"]
    st_agents_sat = st.agents["sat"]
    st_agents_m_kind = st.agents["m_kind"]
    st_agents_m_subj = st.agents["m_subj"]
    st_agents_m_val = st.agents["m_val"]
    st_agents_m_conf = st.agents["m_conf"]
    st_agents_m_stamp = st.agents["m_stamp"]
    st_agents_l2_w = st.agents["l2_w"]
    st_agents_l2_b = st.agents["l2_b"]
    st_agents_last_action = st.agents["last_action"]

    st_cells_stock = st.cells["stock"]
    st_cells_bio = st.cells["bio"]
    st_cells_roughness = st.cells["roughness"]

    st_cell_start = st.cell_start
    st_cell_agents = st.cell_agents
    st_scalars = st.scalars
    st_seed = st.seed
    st_tick = st.tick

    table_features = obj.features
    table_exergy = obj.exergy
    table_atom_counts = obj.atom_counts
    table_bio_cids = obj.bio_cids

    intent_dir = obj.intent_dir
    intent_target_kind = obj.intent_target_kind
    intent_target_id = obj.intent_target_id
    intent_qty = obj.intent_qty
    utilities = obj.utilities
    action_counts = obj.action_counts
    observed_cid = obj.observed_cid

    @ti.kernel
    def k_compute_utilities(current_tick: ti.i32):
        seed = st_seed[None]
        for i in range(n_cap):
            if ti.static(integrated_cadence):
                st_agents_last_action[i] = A_IDLE
            if st_agents_alive[i] == 1 and (not integrated_cadence or
                    (current_tick % period + st_agents_id[i] % period) % period == 0):
                # Genome traits
                learn_genes = ti.cast(st_agents_genome[i, G_LEARN], ti.f32) / 255.0
                risk_genes = ti.cast(st_agents_genome[i, G_RISK], ti.f32) / 255.0
                timepref_genes = ti.cast(st_agents_genome[i, G_TIMEPREF], ti.f32) / 255.0
                trust_genes = ti.cast(st_agents_genome[i, G_TRUST], ti.f32) / 255.0
                social_genes = ti.cast(st_agents_genome[i, G_SOCIAL], ti.f32) / 255.0
                aggr_genes = ti.cast(st_agents_genome[i, G_AGGR], ti.f32) / 255.0
                percept_genes = ti.cast(st_agents_genome[i, G_PERCEPT], ti.f32) / 255.0
                carry_genes = ti.cast(st_agents_genome[i, G_CARRY], ti.f32) / 255.0
                strength_genes = ti.cast(st_agents_genome[i, G_STRENGTH], ti.f32) / 255.0

                radii = ti.floor(1.0 + 4.0 * percept_genes + 0.5)
                discount = 0.8 + 0.19 * timepref_genes
                carry_cap = 4.0 + 16.0 * carry_genes
                vigilance = (percept_genes + 1.0 - risk_genes) / 2.0
                strength = 0.5 + 1.5 * strength_genes

                cur_energy = st_agents_energy[i]
                hunger = ti.max(0.0, ti.min(2.0, (80.0 * base_metab - cur_energy) / (40.0 * base_metab)))
                inv_sum = inv_sum_qty(st_agents_inv_cid, st_agents_inv_qty, i)
                room = ti.max(0.0, carry_cap - inv_sum)

                # Inventory L2 + memory yield prediction
                best_food_slot = 0
                best_food_val = 0.0
                best_food_pred = 0.0
                best_food_inv_conf = 0.0
                max_pred_yield = 0.0
                max_power_est = 0.0

                for s in range(8):
                    cid = st_agents_inv_cid[i, s]
                    qty = st_agents_inv_qty[i, s]
                    pred_yield = 0.0
                    inv_conf = 0.0
                    if cid >= 0:
                        l2_p = 0.0
                        for k in range(8):
                            l2_p += st_agents_l2_w[i, P_ENERGY_YIELD, k] * table_features[cid, k]
                        l2_p += st_agents_l2_b[i, P_ENERGY_YIELD]
                        l2_p = ti.max(0.0, l2_p)

                        # Match memory yield
                        best_slot, eff_conf, v0, v1, v2 = slot_read(
                            st_agents_m_kind, st_agents_m_subj, st_agents_m_val, st_agents_m_conf, st_agents_m_stamp,
                            i, K_PROP, cid, ti.cast(P_ENERGY_YIELD, ti.f32), current_tick, 0.002, 1
                        )
                        weight = ti.max(0.0, eff_conf)
                        pred_yield = (1.0 - weight) * l2_p + weight * ti.max(0.0, v1)
                        inv_conf = weight

                        if pred_yield > max_pred_yield:
                            max_pred_yield = pred_yield

                        if qty > 0.0:
                            p_est = 0.0
                            for k in range(8):
                                p_est += st_agents_l2_w[i, P_POWER, k] * table_features[cid, k]
                            p_est += st_agents_l2_b[i, P_POWER]
                            p_est = ti.max(0.0, p_est)
                            if p_est > max_power_est:
                                max_power_est = p_est

                        if cid >= n_elements:
                            f_val = pred_yield * ti.min(qty, 8.0)
                            if f_val > best_food_val:
                                best_food_val = f_val
                                best_food_slot = s
                                best_food_pred = pred_yield
                                best_food_inv_conf = inv_conf

                # Plant yield belief for food_cid
                food_cid = table_bio_cids[0]
                plant_l2 = 0.0
                for k in range(8):
                    plant_l2 += st_agents_l2_w[i, P_ENERGY_YIELD, k] * table_features[food_cid, k]
                plant_l2 += st_agents_l2_b[i, P_ENERGY_YIELD]
                plant_yield = ti.max(0.1, plant_l2)
                pslot, p_conf, pv0, pv1, pv2 = slot_read(
                    st_agents_m_kind, st_agents_m_subj, st_agents_m_val, st_agents_m_conf, st_agents_m_stamp,
                    i, K_PROP, food_cid, ti.cast(P_ENERGY_YIELD, ti.f32), current_tick, 0.002, 1
                )
                w_plant = ti.max(0.0, p_conf)
                plant_yield = (1.0 - w_plant) * plant_yield + w_plant * ti.max(0.0, pv1)

                # Scan place beliefs and other categories
                current_cell = st_agents_y[i] * width + st_agents_x[i]
                current_richness = 0.0
                current_slot = -1
                best_future_richness = 0.0
                best_place = current_cell

                price_interest = 0.0
                trust = 0.0
                danger = 0.0
                best_ep_conf = -1.0
                learned_act = -1

                for m in range(MEM_SLOTS):
                    km = st_agents_m_kind[i, m]
                    age = ti.max(0, current_tick - st_agents_m_stamp[i, m])
                    conf = st_agents_m_conf[i, m] * ti.exp(-0.002 * ti.cast(age, ti.f32))

                    if km == K_PLACE and st_agents_m_val[i, m, 0] < 0.0:
                        rich = ti.max(0.0, st_agents_m_val[i, m, 1]) * conf
                        cell_m = st_agents_m_subj[i, m]
                        if cell_m == current_cell:
                            if rich > current_richness or current_slot < 0:
                                current_richness = rich
                                current_slot = m
                        px = cell_m % width
                        py = cell_m // width
                        dist = ti.abs(px - st_agents_x[i]) + ti.abs(py - st_agents_y[i])
                        if dist > 0 and ti.cast(dist, ti.f32) <= radii:
                            fut = rich * (discount ** ti.max(1, dist))
                            if fut > best_future_richness:
                                best_future_richness = fut
                                best_place = cell_m
                    elif km == K_PRICE:
                        if conf > price_interest:
                            price_interest = conf
                    elif km == K_TRUST:
                        t_val = st_agents_m_val[i, m, 0] * conf
                        if t_val > trust:
                            trust = t_val
                    elif km == K_DANGER:
                        d_val = st_agents_m_val[i, m, 0] * conf
                        if d_val > danger:
                            danger = d_val
                    elif km == K_EPISODE:
                        act_ep = ti.cast(st_agents_m_val[i, m, 0], ti.i32)
                        if act_ep >= 0 and act_ep < N_ACTIONS:
                            if conf > best_ep_conf:
                                best_ep_conf = conf
                                learned_act = act_ep

                # Base utilities
                for a in range(N_ACTIONS):
                    utilities[i, a] = -30.0

                utilities[i, A_REST] = 0.1 + (1.0 - st_agents_health[i])
                utilities[i, A_STORE] = 0.05 + 0.3 * (1.0 - timepref_genes)

                if best_food_val > 0.01:
                    utilities[i, A_CONSUME] = 2.0 * hunger * ti.min(best_food_val, 24.0) - 0.5
                else:
                    utilities[i, A_CONSUME] = -30.0

                if room > 0.1:
                    utilities[i, A_HARVEST] = (0.15 + 2.0 * hunger) * ti.min(ti.min(current_richness, room), 8.0) * plant_yield * discount - 1.0
                else:
                    utilities[i, A_HARVEST] = -20.0
                if cur_energy > 75.0 * base_metab and room > 3.0:
                    utilities[i, A_HARVEST] = ti.max(utilities[i, A_HARVEST], 1.0 + learn_genes)

                improvement = ti.max(0.0, ti.min(best_future_richness, room) - ti.min(current_richness, room))
                utilities[i, A_MOVE] = (1.0 + 3.0 * hunger) * improvement * (discount ** 2) - 0.3
                if current_richness < 0.15:
                    utilities[i, A_MOVE] += 1.0 + hunger

                if inv_sum > 0.5:
                    utilities[i, A_OFFER] = 0.3 + trust_genes + social_genes
                else:
                    utilities[i, A_OFFER] = -20.0
                utilities[i, A_ACCEPT] = utilities[i, A_OFFER] - 0.1
                utilities[i, A_OFFER] += 0.3 * (price_interest + trust)
                utilities[i, A_ACCEPT] += 0.3 * (price_interest + trust)

                utilities[i, A_TELL] = 0.1 + social_genes
                utilities[i, A_IMITATE] = 0.1 + learn_genes

                if cur_energy > 85.0 * base_metab and best_food_val > 0.1:
                    p_f = best_food_pred
                    utilities[i, A_INVEST] = 4.0 * discount * (1.0 - best_food_inv_conf) * p_f / (1.0 + p_f) * (1.0 + learn_genes) - 2.0
                else:
                    utilities[i, A_INVEST] = -30.0

                if cur_energy > 50.0 * base_metab and inv_sum >= 2.0:
                    utilities[i, A_EXPLORE] = 0.6 + learn_genes + risk_genes
                else:
                    utilities[i, A_EXPLORE] = -20.0

                if inv_sum >= 2.0 and cur_energy > 12.0:
                    utilities[i, A_REACT] = 0.6 + learn_genes
                else:
                    utilities[i, A_REACT] = -20.0

                danger_eff = danger * (0.5 + vigilance)
                utilities[i, A_MOVE] += danger_eff * (1.0 - risk_genes)
                utilities[i, A_STORE] += danger_eff

                if learned_act >= 0:
                    utilities[i, learned_act] += 0.4 * learn_genes * best_ep_conf

                # A_SEIZE cell-mate evaluation
                utilities[i, A_SEIZE] = -30.0
                cell_start_idx = st_cell_start[current_cell]
                cell_end_idx = st_cell_start[current_cell + 1]
                cell_count = cell_end_idx - cell_start_idx
                if cell_count > 1:
                    pick_offset = rng.randint(seed, current_tick, i, ti.i32(18), cell_count - 1)
                    candidate = st_cell_agents[cell_start_idx + pick_offset]
                    jj = candidate
                    if candidate == i:
                        jj = st_cell_agents[cell_end_idx - 1]
                    if jj != i and st_agents_alive[jj] == 1:
                        threat = vigilance * ti.cast(st_agents_last_action[jj] == A_SEIZE, ti.f32)
                        utilities[i, A_STORE] += 2.0 * threat
                        utilities[i, A_MOVE] += threat * (1.0 - risk_genes)
                        jj_qty = inv_sum_qty(st_agents_inv_cid, st_agents_inv_qty, jj)
                        silhouette = 4.0 * ti.ceil(jj_qty / 4.0)

                        u_norm1 = ti.max(1e-7, rng.uniform(seed, current_tick, i, ti.i32(19)))
                        u_norm2 = rng.uniform(seed, current_tick, i, ti.i32(20))
                        z0 = ti.sqrt(-2.0 * ti.log(u_norm1)) * ti.cos(6.28318530718 * u_norm2)
                        vis_sd = 0.55 - 0.2 * vigilance
                        silhouette *= ti.exp(-0.5 * vis_sd * vis_sd + vis_sd * z0)

                        own_val = ti.max(0.5, max_pred_yield)
                        jj_str = ti.cast(st_agents_genome[jj, G_STRENGTH], ti.f32) / 255.0
                        rough_guard = 1.3 * (0.5 + 1.5 * (ti.round(jj_str * 4.0) / 4.0) + 0.25 * ti.cast(st_agents_last_action[jj] == A_STORE, ti.f32))
                        power = strength * (1.0 + max_power_est)
                        denom = ti.max(0.5, 0.5 * (rough_guard + power))
                        prob = 1.0 / (1.0 + ti.exp((rough_guard - power) / denom))
                        loot = ti.min(room, 0.4 * silhouette) * own_val
                        injury_cost = (1.0 - prob) * (2.0 + 4.0 * (1.0 - risk_genes)) + 0.008 * cur_energy
                        gain = 2.0 * (0.3 + hunger) * prob * loot * discount - 0.7 - injury_cost
                        gain -= (1.0 - st_agents_health[i]) * 8.0 + danger_eff + threat
                        if room > 0.1:
                            utilities[i, A_SEIZE] = gain + aggr_genes
                        else:
                            utilities[i, A_SEIZE] = -30.0

    @ti.kernel
    def k_decide(current_tick: ti.i32):
        seed = st_seed[None]
        for i in range(n_cap):
            if st_agents_alive[i] == 1:
                # Decision cadence modulo check
                if (current_tick % period + st_agents_id[i] % period) % period == 0:
                    risk_genes = ti.cast(st_agents_genome[i, G_RISK], ti.f32) / 255.0
                    percept_genes = ti.cast(st_agents_genome[i, G_PERCEPT], ti.f32) / 255.0
                    carry_genes = ti.cast(st_agents_genome[i, G_CARRY], ti.f32) / 255.0
                    radii = ti.floor(1.0 + 4.0 * percept_genes + 0.5)
                    discount = 0.8 + 0.19 * (ti.cast(st_agents_genome[i, G_TIMEPREF], ti.f32) / 255.0)
                    cur_energy = st_agents_energy[i]
                    hunger = ti.max(0.0, ti.min(2.0, (80.0 * base_metab - cur_energy) / (40.0 * base_metab)))

                    # Place details
                    current_cell = st_agents_y[i] * width + st_agents_x[i]
                    current_richness = 0.0
                    current_slot = -1
                    best_future_richness = 0.0
                    best_place = current_cell

                    for m in range(MEM_SLOTS):
                        km = st_agents_m_kind[i, m]
                        if km == K_PLACE and st_agents_m_val[i, m, 0] < 0.0:
                            age = ti.max(0, current_tick - st_agents_m_stamp[i, m])
                            conf = st_agents_m_conf[i, m] * ti.exp(-0.002 * ti.cast(age, ti.f32))
                            rich = ti.max(0.0, st_agents_m_val[i, m, 1]) * conf
                            cell_m = st_agents_m_subj[i, m]
                            if cell_m == current_cell:
                                if rich > current_richness or current_slot < 0:
                                    current_richness = rich
                                    current_slot = m
                            px = cell_m % width
                            py = cell_m // width
                            dist = ti.abs(px - st_agents_x[i]) + ti.abs(py - st_agents_y[i])
                            if dist > 0 and ti.cast(dist, ti.f32) <= radii:
                                fut = rich * (discount ** ti.max(1, dist))
                                if fut > best_future_richness:
                                    best_future_richness = fut
                                    best_place = cell_m

                    harvest_kind = 0
                    if current_slot >= 0:
                        v0 = st_agents_m_val[i, current_slot, 0]
                        harvest_kind = ti.max(0, ti.min(1, ti.cast(-1.0 - v0, ti.i32)))

                    # Food slot details
                    best_food_slot = 0
                    best_food_val = 0.0
                    best_food_pred = 0.0
                    for s in range(8):
                        cid = st_agents_inv_cid[i, s]
                        qty = st_agents_inv_qty[i, s]
                        if cid >= n_elements:
                            l2_p = 0.0
                            for k in range(8):
                                l2_p += st_agents_l2_w[i, P_ENERGY_YIELD, k] * table_features[cid, k]
                            l2_p += st_agents_l2_b[i, P_ENERGY_YIELD]
                            l2_p = ti.max(0.0, l2_p)

                            fslot, eff_conf, fv0, v1, fv2 = slot_read(
                                st_agents_m_kind, st_agents_m_subj, st_agents_m_val, st_agents_m_conf, st_agents_m_stamp,
                                i, K_PROP, cid, ti.cast(P_ENERGY_YIELD, ti.f32), current_tick, 0.002, 1
                            )
                            weight = ti.max(0.0, eff_conf)
                            pred_yield = (1.0 - weight) * l2_p + weight * ti.max(0.0, v1)
                            f_val = pred_yield * ti.min(qty, 8.0)
                            if f_val > best_food_val:
                                best_food_val = f_val
                                best_food_slot = s
                                best_food_pred = pred_yield

                    # Gumbel argmax
                    best_act = 0
                    best_score = -1e9
                    scale = 0.35 + 0.4 * risk_genes
                    for a in range(N_ACTIONS):
                        noise = sample_gumbel(seed, current_tick, i, ti.i32(a)) * scale
                        score = utilities[i, a] + noise
                        if score > best_score:
                            best_score = score
                            best_act = a

                    st_agents_last_action[i] = ti.cast(best_act, ti.i32)
                    ti.atomic_add(action_counts[best_act], 1)

                    # Intent parameters
                    if best_act == A_MOVE:
                        tx = best_place % width
                        ty = best_place // width
                        dx = 0
                        dy = 0
                        if tx > st_agents_x[i]:
                            dx = 1
                        elif tx < st_agents_x[i]:
                            dx = -1
                        if ty > st_agents_y[i]:
                            dy = 1
                        elif ty < st_agents_y[i]:
                            dy = -1

                        if best_future_richness <= current_richness or (dx == 0 and dy == 0):
                            r_dir = rng.randint(seed, current_tick, i, ti.i32(15), 4)
                            if r_dir == 0:
                                dx, dy = 1, 0
                            elif r_dir == 1:
                                dx, dy = -1, 0
                            elif r_dir == 2:
                                dx, dy = 0, 1
                            else:
                                dx, dy = 0, -1
                        elif dx != 0 and dy != 0:
                            dy = 0
                        intent_dir[i] = [dx, dy]

                    elif best_act == A_HARVEST:
                        r_h1 = rng.uniform(seed, current_tick, i, ti.i32(16))
                        if hunger < 0.2 and r_h1 < 0.6:
                            intent_target_kind[i] = 0 # elem
                            intent_target_id[i] = rng.randint(seed, current_tick, i, ti.i32(17), n_elements)
                            intent_qty[i] = 8.0
                        else:
                            intent_target_kind[i] = 1 # bio
                            intent_target_id[i] = harvest_kind
                            est_val = 0.0
                            if current_slot >= 0:
                                est_val = ti.max(0.0, st_agents_m_val[i, current_slot, 1])
                            intent_qty[i] = ti.max(0.01, ti.min(8.0, est_val * 0.9))

                    elif best_act == A_CONSUME:
                        intent_target_kind[i] = 2
                        cid_to_eat = st_agents_inv_cid[i, best_food_slot]
                        intent_target_id[i] = cid_to_eat
                        f_v = best_food_val
                        denom = ti.max(1e-9, best_food_pred)
                        intent_qty[i] = ti.min(8.0, f_v / denom)

    @ti.func
    def resolve_one(i, current_tick):
        observed_cid[i] = -1
        if st_agents_alive[i] == 1:
            if (current_tick % period + st_agents_id[i] % period) % period == 0:
                act = st_agents_last_action[i]

                # 1. Resolve Move
                if act == A_MOVE:
                    x0 = st_agents_x[i]
                    y0 = st_agents_y[i]
                    dx = intent_dir[i][0]
                    dy = intent_dir[i][1]
                    nx = ti.max(0, ti.min(width - 1, x0 + dx))
                    ny = ti.max(0, ti.min(height - 1, y0 + dy))
                    st_agents_x[i] = nx
                    st_agents_y[i] = ny
                    if dx != 0 or dy != 0:
                        cell_idx = ny * width + nx
                        rough = st_cells_roughness[cell_idx]
                        cost = 0.1 * base_metab * (1.0 + rough)
                        before = st_agents_energy[i]
                        st_agents_energy[i] = ti.max(0.0, before - cost)
                        paid = before - st_agents_energy[i]
                        ti.atomic_add(st_scalars[0], paid)

                # 2. Resolve Harvest
                elif act == A_HARVEST:
                    cur_cell = st_agents_y[i] * width + st_agents_x[i]
                    carry_genes = ti.cast(st_agents_genome[i, G_CARRY], ti.f32) / 255.0
                    carry_cap = 4.0 + 16.0 * carry_genes
                    inv_sum = inv_sum_qty(st_agents_inv_cid, st_agents_inv_qty, i)
                    room = ti.max(0.0, carry_cap - inv_sum)
                    amount = ti.max(0.0, ti.min(intent_qty[i], room))
                    t_kind = intent_target_kind[i]
                    t_id = intent_target_id[i]

                    if t_kind == 0: # element
                        raw = inv_minerals_qty(st_agents_inv_cid, st_agents_inv_qty, i, n_elements)
                        allowed = ti.max(0.0, 0.35 * carry_cap - raw)
                        amount = ti.min(amount, allowed)
                        harvested = ecology_harvest(st_cells_stock, cur_cell, t_id, amount)
                        stored = inv_add(st_agents_inv_cid, st_agents_inv_qty, st_agents_inv_age, i, t_id, ti.min(room, harvested), 0.0)
                        if stored > 0.0:
                            observed_cid[i] = t_id
                        if harvested > stored:
                            ecology_emit(st_cells_stock, cur_cell, t_id, harvested - stored)
                    elif t_kind == 1: # bio
                        harvested = ecology_harvest_bio(st_cells_bio, cur_cell, t_id, amount)
                        cid = table_bio_cids[t_id]
                        stored = inv_add(st_agents_inv_cid, st_agents_inv_qty, st_agents_inv_age, i, cid, ti.min(room, harvested), 0.0)
                        if stored > 0.0:
                            observed_cid[i] = cid
                        if harvested > stored:
                            ti.atomic_add(st_cells_bio[cur_cell, t_id], harvested - stored)

                # 3. Resolve Consume
                elif act == A_CONSUME:
                    cur_cell = st_agents_y[i] * width + st_agents_x[i]
                    cid = intent_target_id[i]
                    req_q = intent_qty[i]
                    q = inv_remove(st_agents_inv_cid, st_agents_inv_qty, st_agents_inv_age, i, cid, req_q)
                    if q > 0.0:
                        observed_cid[i] = cid
                        avail = table_exergy[cid] * q
                        assim_gene = ti.cast(st_agents_genome[i, G_ASSIM], ti.f32) / 255.0
                        efficiency = ti.min(0.95, 0.8 * (0.5 + 1.0 * assim_gene))
                        before = st_agents_energy[i]
                        st_agents_energy[i] = before + avail * efficiency
                        gain = st_agents_energy[i] - before
                        heat = avail - gain
                        ti.atomic_add(st_scalars[0], heat)

                        # Return constituent atoms to cell stock
                        if cid < n_elements:
                            ecology_emit(st_cells_stock, cur_cell, cid, q)
                            st_agents_sat[i, cid] += q
                        else:
                            for e in range(n_elements):
                                cnt = table_atom_counts[cid, e]
                                if cnt > 0.0:
                                    ecology_emit(st_cells_stock, cur_cell, e, q * cnt)
                                    st_agents_sat[i, e] += q * cnt

                # 4. Resolve Rest / Store
                elif act == A_REST or act == A_STORE:
                    st_agents_health[i] = ti.min(1.0, st_agents_health[i] + 0.003)

    @ti.kernel
    def k_resolve(current_tick: ti.i32):
        for i in range(n_cap):
            resolve_one(i, current_tick)

    @ti.kernel
    def k_resolve_device(current_tick: ti.i32):
        # Bins refer to pre-move cells. Harvesters/consumers stay in their
        # original cell; movers never touch stock. Thus one cell owns all
        # resource writes and scarce-stock allocation has stable row order.
        for cell in range(st.n_cells):
            for pos in range(st_cell_start[cell], st_cell_start[cell + 1]):
                resolve_one(st_cell_agents[pos], current_tick)

    obj._k_compute_utilities = k_compute_utilities
    obj._k_decide = k_decide
    obj._k_resolve = k_resolve

    def step_device(tick):
        # The integrator owns st.tick and supplies the host tick argument.
        obj._k_compute_utilities(int(tick))
        obj._k_decide(int(tick))
        k_resolve_device(int(tick))

    obj.step_device = step_device

    def compute_utilities(tick=None):
        t = st.tick[None] if tick is None else int(tick)
        st.tick[None] = t
        obj._k_compute_utilities(t)

    def decide(tick=None):
        t = st.tick[None] if tick is None else int(tick)
        st.tick[None] = t
        obj._k_compute_utilities(t)
        obj._k_decide(t)

    def resolve(tick=None):
        t = st.tick[None] if tick is None else int(tick)
        st.tick[None] = t
        obj._k_resolve(t)

    def step(tick=None):
        t = st.tick[None] if tick is None else int(tick)
        st.tick[None] = t
        decide(t)
        resolve(t)

    obj.compute_utilities = compute_utilities
    obj.decide = decide
    obj.resolve = resolve
    obj.step = step

    return obj
