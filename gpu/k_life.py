"""Life mechanics kernel (Taichi). Card G2.

Port from thermobox/sim.py + thermobox/genetics.py:
- per-tick metabolism (base_metab*metab trait + gene cost + toxicity)
- ageing and soft senescence death
- death handling (inventory dropped to cell via emit; slot freed onto a device free-list)
- births (parent selection by energy > threshold and fecundity draw,
  child slot from the free-list via atomic pop, endowment energy moved from parent to child,
  genome crossover+mutation per bit, ~30% knowledge inheritance with conf*0.6/hops+1)
- bin_agents (counting sort of alive agents by cell into st.cell_start/st.cell_agents)
- counters: [0]=alive, [1]=births, [2]=deaths, [3]=violent deaths, [4]=trades
- scalars: [0]=heat dissipated, [1]=mass emitted
"""
import numpy as np
import os
import taichi as ti

from thermobox.contracts import (
    N_GENES,
    INV_SLOTS,
    MEM_SLOTS,
    PROP_DIM,
    CELL_WASTE_SLOTS,
    G_METAB,
    G_FECUND,
    G_LONGEV,
    G_TOXRES,
    G_PERCEPT,
    P_TOXICITY,
)
from thermobox import genetics
from gpu import rng


# RNG stream IDs for life mechanics
STREAM_SENESCENCE = 100
STREAM_FECUND = 101
STREAM_BIRTH_POS = 102
STREAM_CROSSOVER = 200  # + g (200..215)
STREAM_MUT = 300        # + g * 8 + b (300..427)
STREAM_KNOW = 500       # + s (500..531)

# Precomputed trait tables from thermobox.genetics
TRAIT_LO = tuple(float(x) for x in genetics.TRAIT_RANGES[:, 0])
TRAIT_HI = tuple(float(x) for x in genetics.TRAIT_RANGES[:, 1])
SCALED_WEIGHTS = tuple(float(x) for x in (genetics._COST_WEIGHTS * genetics._COST_SCALE))

MUTATION_RATE = float(genetics.MUTATION_RATE)
ASEXUAL_MUTATION_RATE = float(genetics.ASEXUAL_MUTATION_RATE)
CHILD_ENDOWMENT = float(genetics.CHILD_ENDOWMENT)
BIRTH_COST = float(genetics.BIRTH_COST)
REPRO_RESERVE = float(genetics.REPRO_RESERVE)
KNOWLEDGE_FRACTION = float(genetics.KNOWLEDGE_FRACTION)


def _floor_legacy():
    """Old launch sequence for A/B comparison (THERMOBOX_FLOOR_LEGACY=1)."""
    return os.environ.get("THERMOBOX_FLOOR_LEGACY", "0") == "1"


def build(st, cfg, **tables):
    """Build and return Life engine closing over GpuState `st` and WorldConfig `cfg`."""
    n_cap = st.n_cap
    n_cells = st.n_cells
    width = int(cfg.width)
    height = int(cfg.height)
    base_metab = float(cfg.base_metab)
    ticks_per_day = int(cfg.ticks_per_day)
    deterministic_births = bool(tables.get("deterministic_births", False))
    exergy_table = tables.get("exergy")
    has_exergy = exergy_table is not None

    # Device free-list: holds inactive agent slots
    free_list = ti.field(ti.i32, shape=(n_cap,))
    free_len = ti.field(ti.i32, shape=())
    next_id = ti.field(ti.i32, shape=())
    birth_alive = ti.field(ti.i32, shape=(n_cap,))
    birth_ids_allowed = ti.field(ti.i32, shape=())
    toxicity_cache = ti.field(ti.f32, shape=(n_cells,))

    # Auxiliary field for bin_agents counting sort
    cell_offsets = ti.field(ti.i32, shape=(n_cells,))
    cell_heat = ti.field(ti.f32, shape=(n_cells,))
    cell_emitted = ti.field(ti.f32, shape=(n_cells,))
    heat_error = ti.field(ti.f32, shape=(n_cells,))
    emitted_error = ti.field(ti.f32, shape=(n_cells,))
    waste_error = ti.field(ti.f32, shape=(n_cells, CELL_WASTE_SLOTS))
    stock_error = ti.field(ti.f32, shape=(n_cells, st.n_elements))
    birth_heat = ti.field(ti.f32, shape=())

    # Constant arrays for traits & weights
    trait_lo_field = ti.field(ti.f32, shape=(16,))
    trait_hi_field = ti.field(ti.f32, shape=(16,))
    cost_weights_field = ti.field(ti.f32, shape=(16,))
    trait_lo_field.from_numpy(np.asarray(TRAIT_LO, dtype=np.float32))
    trait_hi_field.from_numpy(np.asarray(TRAIT_HI, dtype=np.float32))
    cost_weights_field.from_numpy(np.asarray(SCALED_WEIGHTS, dtype=np.float32))

    # Property table tox[cid] (if provided in tables, else zero field)
    tox_table = tables.get("tox")
    chem = tables.get("chem")
    if tox_table is None and chem is not None:
        tox_table = np.asarray([chem.properties(cid)[P_TOXICITY]
                                for cid in range(chem.n_compounds)], np.float32)
    if tox_table is None:
        tox_len = max(int(st.n_elements * 4), 64)
        tox = ti.field(ti.f32, shape=(tox_len,))
    else:
        tox_len = tox_table.shape[0]
        if isinstance(tox_table, ti.Field):
            tox = tox_table
        else:
            tox = ti.field(ti.f32, shape=(tox_len,))
            tox.from_numpy(np.asarray(tox_table, np.float32))

    # ---- Device Functions (@ti.func) ----

    # As in Ecology.emit, a full waste row mineralizes the evicted compound.
    # Keep the compound composition even when only atom_counts was supplied.
    element_count = st.n_elements
    supplied_counts = tables.get("atom_counts")
    count_size = max(element_count, 64, chem.n_compounds if chem is not None else 0,
                     len(supplied_counts) if supplied_counts is not None else 0)
    counts = np.zeros((count_size, element_count), np.float32)
    counts[:element_count] = np.eye(element_count, dtype=np.float32)
    if chem is not None:
        for cid in range(chem.n_compounds):
            counts[cid] = np.bincount(chem.graph(cid)[0], minlength=element_count)
    if supplied_counts is not None:
        counts[:len(supplied_counts)] = np.asarray(supplied_counts, np.float32)
    atom_counts = ti.field(ti.f32, shape=counts.shape)
    atom_counts.from_numpy(counts)

    @ti.func
    def compensated_add(total, error, amount):
        # One cell owns its entire row. Compensate repeated f32 additions:
        # serializing the emitter alone does not prevent dense-cell drift.
        adjusted = amount - error
        updated = total + adjusted
        return updated, (updated - total) - adjusted

    @ti.func
    def add_heat(cell, amount):
        total, error = compensated_add(cell_heat[cell], heat_error[cell], amount)
        cell_heat[cell] = total
        heat_error[cell] = error

    @ti.func
    def emit(cell, cid, qty):
        slot, free = -1, -1
        for s in range(CELL_WASTE_SLOTS):
            if st.cells["waste_cid"][cell, s] == cid:
                slot = s
            if free < 0 and (st.cells["waste_cid"][cell, s] < 0
                             or st.cells["waste_qty"][cell, s] <= 0.0):
                free = s
        if slot < 0:
            slot = free
            if slot < 0:
                slot = 0
                for s in range(1, CELL_WASTE_SLOTS):
                    first = st.cells["waste_cid"][cell, s] < element_count
                    second = st.cells["waste_cid"][cell, slot] < element_count
                    if ((first and not second) or (first == second
                            and st.cells["waste_qty"][cell, s]
                                < st.cells["waste_qty"][cell, slot])):
                        slot = s
                old_cid = st.cells["waste_cid"][cell, slot]
                old_qty = st.cells["waste_qty"][cell, slot]
                if ti.static(has_exergy):
                    add_heat(cell, exergy_table[old_cid] * old_qty)
                for e in range(element_count):
                    # Transfer the rounding residual as well as the stored
                    # quantity; it belongs to the evicted compound.
                    amount = atom_counts[old_cid, e] * old_qty
                    total, error = compensated_add(st.cells["stock"][cell, e],
                                                    stock_error[cell, e], amount)
                    total, error = compensated_add(total, error,
                        -atom_counts[old_cid, e] * waste_error[cell, slot])
                    st.cells["stock"][cell, e] = total
                    stock_error[cell, e] = error
            st.cells["waste_cid"][cell, slot] = cid
            st.cells["waste_qty"][cell, slot] = 0.0
            waste_error[cell, slot] = 0.0
        total, error = compensated_add(st.cells["waste_qty"][cell, slot],
                                       waste_error[cell, slot], qty)
        st.cells["waste_qty"][cell, slot] = total
        waste_error[cell, slot] = error
        total, error = compensated_add(cell_emitted[cell], emitted_error[cell], qty)
        cell_emitted[cell] = total
        emitted_error[cell] = error

    @ti.func
    def handle_death(i, cell):
        """Execute agent death: emit inventory, dissipate remaining energy, free slot."""
        for s in ti.static(range(INV_SLOTS)):
            cid = st.agents["inv_cid"][i, s]
            qty = st.agents["inv_qty"][i, s]
            if cid >= 0 and qty > 0.0:
                emit(cell, cid, qty)
            st.agents["inv_cid"][i, s] = -1
            st.agents["inv_qty"][i, s] = 0.0
            st.agents["inv_age"][i, s] = 0.0

        # Dissipate remaining free energy to heat
        rem_energy = st.agents["energy"][i]
        if rem_energy > 0.0:
            add_heat(cell, rem_energy)
            st.agents["energy"][i] = 0.0

        st.agents["health"][i] = 0.0
        st.agents["alive"][i] = 0
        ti.atomic_add(st.counters[2], 1)  # deaths counter

        # Return slot to free list
        slot_pos = ti.atomic_add(free_len[None], 1)
        if slot_pos < n_cap:
            free_list[slot_pos] = i

    @ti.func
    def init_child(parent_i, mate_j, child, cur_tick):
        """Initialize all contract fields of the new child agent."""
        # 1. Neighbor cell selection (within bounds, no wrap)
        cx = st.agents["x"][parent_i]
        cy = st.agents["y"][parent_i]
        nx = ti.Vector([cx, cx - 1, cx + 1, cx, cx])
        ny = ti.Vector([cy, cy, cy, cy - 1, cy + 1])
        valid = ti.Vector([0] * 5)
        count = 0
        for d in range(5):
            if 0 <= nx[d] < width and 0 <= ny[d] < height:
                valid[count] = d
                count += 1
        pick = valid[rng.randint(st.seed[None], cur_tick, parent_i, STREAM_BIRTH_POS, count)]
        cx, cy = nx[pick], ny[pick]
        st.agents["x"][child] = cx
        st.agents["y"][child] = cy

        # 2. Vital & identity fields
        st.agents["alive"][child] = 1
        st.agents["is_player"][child] = 0
        new_child_id = ti.atomic_add(next_id[None], 1)
        st.agents["id"][child] = new_child_id
        st.agents["parent"][child] = st.agents["id"][parent_i]
        st.agents["born"][child] = cur_tick
        st.agents["health"][child] = 1.0
        endowment = CHILD_ENDOWMENT * base_metab
        st.agents["energy"][child] = endowment
        st.agents["wealth_peak"][child] = endowment
        st.agents["age_ticks"][child] = 0
        st.agents["kills"][child] = 0
        st.agents["last_action"][child] = 0
        st.agents["attacked_by"][child] = -1

        # 3. Clean inventory & satiety
        for s in ti.static(range(INV_SLOTS)):
            st.agents["inv_cid"][child, s] = -1
            st.agents["inv_qty"][child, s] = 0.0
            st.agents["inv_age"][child, s] = 0.0
        for el in ti.static(range(16)):
            st.agents["sat"][child, el] = 0.0

        # 4. Genome crossover & bit mutation
        p_mut = MUTATION_RATE if mate_j >= 0 else ASEXUAL_MUTATION_RATE
        for g in range(N_GENES):
            base_gene = ti.u32(0)
            if mate_j >= 0:
                g1 = ti.cast(st.agents["genome"][parent_i, g], ti.u32)
                g2 = ti.cast(st.agents["genome"][mate_j, g], ti.u32)
                mask = rng.mix(st.seed[None], cur_tick, parent_i, STREAM_CROSSOVER + g) & ti.u32(0xFF)
                base_gene = (g1 & mask) | (g2 & (~mask & ti.u32(0xFF)))
            else:
                base_gene = ti.cast(st.agents["genome"][parent_i, g], ti.u32)

            for b in range(8):
                r_bit = rng.uniform(st.seed[None], cur_tick, parent_i, STREAM_MUT + g * 8 + b)
                if r_bit < p_mut:
                    base_gene = base_gene ^ (ti.u32(1) << b)

            st.agents["genome"][child, g] = ti.cast(base_gene, ti.i32)

        # 5. CPU uses stochastic rounding of the COUNT, then samples without
        # replacement, rather than 32 independent Bernoulli decisions.
        occupied = 0
        for s in range(MEM_SLOTS):
            if st.agents["m_kind"][parent_i, s] != 0 and st.agents["m_conf"][parent_i, s] > 0:
                occupied += 1
        expected = KNOWLEDGE_FRACTION * occupied
        inherit_count = ti.cast(ti.floor(expected), ti.i32)
        if rng.uniform(st.seed[None], cur_tick, parent_i, STREAM_KNOW + MEM_SLOTS) < expected - inherit_count:
            inherit_count += 1
        for s in range(MEM_SLOTS):
            k = st.agents["m_kind"][parent_i, s]
            conf = st.agents["m_conf"][parent_i, s]
            if k != 0 and conf > 0.0:
                r_know = rng.uniform(st.seed[None], cur_tick, parent_i, STREAM_KNOW + s)
                rank = 0
                for other in range(MEM_SLOTS):
                    if st.agents["m_kind"][parent_i, other] != 0 and st.agents["m_conf"][parent_i, other] > 0:
                        other_key = rng.uniform(st.seed[None], cur_tick, parent_i, STREAM_KNOW + other)
                        if other_key < r_know or (other_key == r_know and other < s):
                            rank += 1
                if rank < inherit_count:
                    st.agents["m_kind"][child, s] = k
                    st.agents["m_subj"][child, s] = st.agents["m_subj"][parent_i, s]
                    st.agents["m_val"][child, s, 0] = st.agents["m_val"][parent_i, s, 0]
                    st.agents["m_val"][child, s, 1] = st.agents["m_val"][parent_i, s, 1]
                    st.agents["m_val"][child, s, 2] = st.agents["m_val"][parent_i, s, 2]
                    st.agents["m_stamp"][child, s] = st.agents["m_stamp"][parent_i, s]
                    st.agents["m_conf"][child, s] = conf * 0.6
                    st.agents["m_hops"][child, s] = ti.min(st.agents["m_hops"][parent_i, s] + 1, 127)
                    st.agents["m_src"][child, s] = st.agents["id"][parent_i]
                else:
                    st.agents["m_kind"][child, s] = 0
                    st.agents["m_subj"][child, s] = 0
                    st.agents["m_val"][child, s, 0] = 0.0
                    st.agents["m_val"][child, s, 1] = 0.0
                    st.agents["m_val"][child, s, 2] = 0.0
                    st.agents["m_stamp"][child, s] = 0
                    st.agents["m_conf"][child, s] = 0.0
                    st.agents["m_hops"][child, s] = 0
                    st.agents["m_src"][child, s] = -1
            else:
                st.agents["m_kind"][child, s] = 0
                st.agents["m_subj"][child, s] = 0
                st.agents["m_val"][child, s, 0] = 0.0
                st.agents["m_val"][child, s, 1] = 0.0
                st.agents["m_val"][child, s, 2] = 0.0
                st.agents["m_stamp"][child, s] = 0
                st.agents["m_conf"][child, s] = 0.0
                st.agents["m_hops"][child, s] = 0
                st.agents["m_src"][child, s] = -1

        # 6. L2 linear model inheritance
        for d in range(PROP_DIM):
            if mate_j < 0:
                st.agents["l2_b"][child, d] = 0.5 * st.agents["l2_b"][parent_i, d]
                for f in range(8):
                    st.agents["l2_w"][child, d, f] = 0.5 * st.agents["l2_w"][parent_i, d, f]
            else:
                st.agents["l2_b"][child, d] = (
                    0.25 * st.agents["l2_b"][parent_i, d] + 0.25 * st.agents["l2_b"][mate_j, d]
                )
                for f in range(8):
                    st.agents["l2_w"][child, d, f] = (
                        0.25 * st.agents["l2_w"][parent_i, d, f] + 0.25 * st.agents["l2_w"][mate_j, d, f]
                    )

        ti.atomic_add(st.counters[1], 1)  # births counter

    # ---- Kernels (@ti.kernel) ----

    @ti.kernel
    def _k_init_free_list():
        free_len[None] = 0
        for i in range(n_cap):
            if st.agents["alive"][i] == 0:
                idx = ti.atomic_add(free_len[None], 1)
                free_list[idx] = i

    @ti.kernel
    def _k_init_next_id():
        m = 0
        for i in range(n_cap):
            if st.agents["id"][i] > m:
                ti.atomic_max(m, st.agents["id"][i])
        next_id[None] = ti.min(m, 2147483646) + 1

    @ti.kernel
    def _k_bin_clear():
        for c in range(n_cells + 1):
            st.cell_start[c] = 0

    @ti.kernel
    def _k_bin_count():
        for i in range(n_cap):
            if st.agents["alive"][i] != 0:
                cell = st.agents["y"][i] * width + st.agents["x"][i]
                if cell >= 0 and cell < n_cells:
                    ti.atomic_add(st.cell_start[cell + 1], 1)

    @ti.kernel
    def _k_bin_prefix_sum():
        for _ in range(1):
            for c in range(1, n_cells + 1):
                st.cell_start[c] += st.cell_start[c - 1]
            st.counters[0] = st.cell_start[n_cells]  # total alive
            for c in range(n_cells):
                cell_offsets[c] = st.cell_start[c]

    @ti.kernel
    def _k_bin_init_offsets():
        for c in range(n_cells):
            cell_offsets[c] = st.cell_start[c]

    @ti.kernel
    def _k_bin_scatter():
        for i in range(n_cap):
            if st.agents["alive"][i] != 0:
                cell = st.agents["y"][i] * width + st.agents["x"][i]
                if cell >= 0 and cell < n_cells:
                    slot = ti.atomic_add(cell_offsets[cell], 1)
                    st.cell_agents[slot] = i

    @ti.kernel
    def _k_cache_toxicity():
        for cell in range(n_cells):
            total = 0.0
            weighted = 0.0
            for s in range(CELL_WASTE_SLOTS):
                cid = st.cells["waste_cid"][cell, s]
                qty = st.cells["waste_qty"][cell, s]
                if 0 <= cid < tox_len and qty > 0.0:
                    weighted += tox[cid] * qty
                    total += qty
            toxicity_cache[cell] = weighted / total if total > 0.0 else 0.0

    @ti.func
    def metab_cell(cell_owner, cur_tick):
        for occupant in range(st.cell_start[cell_owner], st.cell_start[cell_owner + 1]):
            i = st.cell_agents[occupant]
            if st.agents["alive"][i] != 0:
                x = st.agents["x"][i]
                y = st.agents["y"][i]
                cell = y * width + x

                # 1. Genome traits
                byte_metab = ti.cast(st.agents["genome"][i, G_METAB], ti.f32)
                metab_trait = 0.7 + 0.6 * (byte_metab / 255.0)

                byte_toxres = ti.cast(st.agents["genome"][i, G_TOXRES], ti.f32)
                toxres_val = byte_toxres / 255.0

                byte_longev = ti.cast(st.agents["genome"][i, G_LONGEV], ti.f32)
                longev_trait = 0.6 + 1.0 * (byte_longev / 255.0)

                # 2. Gene cost
                g_cost = 0.0
                for g in ti.static(range(N_GENES)):
                    byte_val = ti.cast(st.agents["genome"][i, g], ti.f32)
                    norm = byte_val * (1.0 / 255.0)
                    norm_2_5 = norm * norm * ti.sqrt(norm)
                    g_cost += norm_2_5 * SCALED_WEIGHTS[g]

                # Snapshot before deaths, matching the CPU batch exposure.
                cell_tox = toxicity_cache[cell]
                exposure = cell_tox * (1.0 - toxres_val)

                # 4. Total metabolic cost
                cur_energy = st.agents["energy"][i]
                surplus = ti.max(0.0, cur_energy - 80.0 * base_metab)
                cost = (
                    base_metab * metab_trait
                    + g_cost
                    + 0.1 * exposure
                    + 0.002 * surplus
                )

                # 5. Apply cost & update energy
                new_energy = ti.max(0.0, cur_energy - cost)
                paid = cur_energy - new_energy
                add_heat(cell_owner, paid)
                st.agents["energy"][i] = new_energy

                # 6. Update health, age_ticks, sat, wealth_peak
                cur_health = st.agents["health"][i]
                new_health = ti.max(0.0, cur_health - 0.0005 * exposure)
                st.agents["health"][i] = new_health

                age = ti.min(st.agents["age_ticks"][i], 2147483646) + 1
                st.agents["age_ticks"][i] = age

                for el in ti.static(range(16)):
                    st.agents["sat"][i, el] *= 0.99

                st.agents["wealth_peak"][i] = ti.max(st.agents["wealth_peak"][i], new_energy)

                # 7. Senescence hazard
                lifespan = ti.cast(ticks_per_day * 50, ti.f32) * longev_trait
                hazard = 0.0
                x0 = ti.cast(age, ti.f32) / lifespan
                step_age = 1.0 / lifespan
                if x0 > 10.0:
                    hazard = 1.0
                else:
                    # Stable binomial difference; avoid subtracting nearly
                    # equal sixth powers (and age+1 overflowing i32).
                    delta = (step_age ** 6 + 6.0 * x0 * step_age ** 5
                             + 15.0 * x0 ** 2 * step_age ** 4
                             + 20.0 * x0 ** 3 * step_age ** 3
                             + 15.0 * x0 ** 4 * step_age ** 2
                             + 6.0 * x0 ** 5 * step_age)
                    hazard = 1.0 - ti.exp(-delta)

                r_sen = rng.uniform(st.seed[None], cur_tick, i, STREAM_SENESCENCE)
                old_death = r_sen < hazard

                # 8. Check death
                if new_energy <= 0.0 or new_health <= 0.0 or old_death:
                    handle_death(i, cell_owner)

    @ti.kernel
    def _k_metabolism(cur_tick: ti.i32):
        for cell_owner in range(n_cells):
            cell_heat[cell_owner] = 0.0
            cell_emitted[cell_owner] = 0.0
            heat_error[cell_owner] = 0.0
            emitted_error[cell_owner] = 0.0
            for s in range(CELL_WASTE_SLOTS):
                waste_error[cell_owner, s] = 0.0
            for e in range(element_count):
                stock_error[cell_owner, e] = 0.0
            metab_cell(cell_owner, cur_tick)

    @ti.kernel
    def _k_metab_device(cur_tick: ti.i32):
        # Fused hot path: toxicity cache + accumulator clear + metabolism in
        # one launch. The cache is computed per cell before that cell's
        # occupants are processed, so exposure still reflects pre-death
        # waste exactly as with the separate _k_cache_toxicity kernel.
        for cell_owner in range(n_cells):
            total = 0.0
            weighted = 0.0
            for s in range(CELL_WASTE_SLOTS):
                cid = st.cells["waste_cid"][cell_owner, s]
                qty = st.cells["waste_qty"][cell_owner, s]
                if 0 <= cid < tox_len and qty > 0.0:
                    weighted += tox[cid] * qty
                    total += qty
            toxicity_cache[cell_owner] = weighted / total if total > 0.0 else 0.0
            cell_heat[cell_owner] = 0.0
            cell_emitted[cell_owner] = 0.0
            heat_error[cell_owner] = 0.0
            emitted_error[cell_owner] = 0.0
            for s in range(CELL_WASTE_SLOTS):
                waste_error[cell_owner, s] = 0.0
            for e in range(element_count):
                stock_error[cell_owner, e] = 0.0
            metab_cell(cell_owner, cur_tick)

    @ti.kernel
    def _k_clear_birth_heat():
        birth_heat[None] = 0.0

    @ti.kernel
    def _k_birth_snapshot():
        birth_ids_allowed[None] = ti.cast(next_id[None] <= 2147483647 - n_cap, ti.i32)
        for i in range(n_cap):
            birth_alive[i] = st.agents["alive"][i]

    @ti.kernel
    def _k_birth_prep():
        # Fused hot path: id-headroom guard + live snapshot + heat clear in
        # one launch (replaces _k_birth_snapshot + _k_clear_birth_heat).
        birth_ids_allowed[None] = ti.cast(next_id[None] <= 2147483647 - n_cap, ti.i32)
        birth_heat[None] = 0.0
        for i in range(n_cap):
            birth_alive[i] = st.agents["alive"][i]

    @ti.kernel
    def _k_births(cur_tick: ti.i32):
        ti.loop_config(serialize=deterministic_births)
        for i in range(n_cap):
            # Nested guards matter: Taichi does not short-circuit Python
            # 'and' by default. Never even read a newborn's mutable fields.
            if birth_alive[i] != 0:
                if birth_ids_allowed[None] != 0 and st.agents["health"][i] > 0.0:
                    if st.agents["age_ticks"][i] >= 4 * ticks_per_day:
                        byte_fecund = ti.cast(st.agents["genome"][i, G_FECUND], ti.f32)
                        fecund_trait = 0.5 + 1.5 * (byte_fecund / 255.0)
                        endowment = CHILD_ENDOWMENT * base_metab
                        cost = BIRTH_COST * base_metab
                        repro_reserve = REPRO_RESERVE * base_metab / fecund_trait
                        threshold = endowment + cost + repro_reserve
                        cur_energy = st.agents["energy"][i]

                        if cur_energy > threshold and cur_energy > 55.0 * base_metab:
                            r_fecund = rng.uniform(st.seed[None], cur_tick, i, STREAM_FECUND)
                            if r_fecund < 0.006 * fecund_trait:
                                # Attempt birth: atomic pop from device free-list
                                prev = ti.atomic_add(free_len[None], -1)
                                if prev > 0:
                                    child = free_list[prev - 1]
                                    # Parent pays endowment + birth heat
                                    st.agents["energy"][i] -= (endowment + cost)
                                    ti.atomic_add(birth_heat[None], cost)

                                    # Find living mate in same cell
                                    cell = st.agents["y"][i] * width + st.agents["x"][i]
                                    mate = -1
                                    c_start = st.cell_start[cell]
                                    c_end = st.cell_start[cell + 1]
                                    for idx in range(c_start, c_end):
                                        cand = st.cell_agents[idx]
                                        if mate < 0 and cand != i and birth_alive[cand] != 0:
                                            mate = cand

                                    # Initialize child
                                    init_child(i, mate, child, cur_tick)
                                else:
                                    # Free-list empty: revert atomic pop
                                    ti.atomic_add(free_len[None], 1)

    # Integrated runner hooks: no Python field reads or downloads.
    @ti.kernel
    def _k_device_totals():
        heat = 0.0
        emitted = 0.0
        for c in range(n_cells):
            heat += cell_heat[c]
            emitted += cell_emitted[c]
        st.scalars[0] += heat + birth_heat[None]
        st.scalars[1] += emitted

    @ti.kernel
    def _k_device_free():
        # Parallel atomic append; a serial scan runs only when
        # deterministic_births requires a reproducible free-list order.
        # (The old unconditional serialize=True scanned up to 200k slots
        # on a single thread every tick: a fixed floor.)
        free_len[None] = 0
        ti.loop_config(serialize=deterministic_births)
        for i in range(n_cap):
            if st.agents["alive"][i] == 0:
                idx = ti.atomic_add(free_len[None], 1)
                free_list[idx] = i

    # ---- Life Engine Interface ----

    class LifeEngine:
        def __init__(self):
            self.st = st
            self.cfg = cfg
            self.free_list = free_list
            self.free_len = free_len
            self.next_id = next_id
            self.cell_offsets = cell_offsets
            self.trait_lo = trait_lo_field
            self.trait_hi = trait_hi_field
            self.cost_weights = cost_weights_field
            self.tox = tox
            self._heat_f64 = float(st.scalars[0])
            self._emitted_f64 = float(st.scalars[1])
            self._last_s0 = float(st.scalars[0])
            self._last_s1 = float(st.scalars[1])
            self.init_free_list()

        def _sync_scalars(self):
            cur_s0 = float(st.scalars[0])
            if abs(cur_s0 - self._last_s0) > 1e-4:
                self._heat_f64 = cur_s0
            cur_s1 = float(st.scalars[1])
            if abs(cur_s1 - self._last_s1) > 1e-4:
                self._emitted_f64 = cur_s1

        def _apply_scalars(self):
            st.scalars[0] = np.float32(self._heat_f64)
            st.scalars[1] = np.float32(self._emitted_f64)
            self._last_s0 = float(st.scalars[0])
            self._last_s1 = float(st.scalars[1])

        def init_free_list(self):
            """Scan current agents table and populate device free-list and next_id."""
            _k_init_free_list()
            _k_init_next_id()

        def free_count(self) -> int:
            """Return current number of free slots on device free-list."""
            return int(self.free_len[None])

        def step_device(self, tick, births_hook=None):
            """Use current-position bins; leave all accounting on device."""
            if _floor_legacy():
                if births_hook is None:
                    _k_device_free()
                _k_cache_toxicity()
                _k_metabolism(int(tick))
                _k_birth_snapshot()
                _k_clear_birth_heat()
                if births_hook is None:
                    _k_device_free()
                    _k_births(int(tick))
                else:
                    births_hook(int(tick))
                _k_device_totals()
                return
            _k_metab_device(int(tick))
            _k_birth_prep()
            if births_hook is None:
                _k_device_free()
                _k_births(int(tick))
            else:
                births_hook(int(tick))
            _k_device_totals()

        def refresh_atom_counts(self, values):
            atom_counts.from_numpy(np.asarray(values, np.float32))

        def bin_agents(self):
            """Counting sort alive agents into st.cell_start and st.cell_agents."""
            _k_bin_clear()
            _k_bin_count()
            _k_bin_prefix_sum()
            if _floor_legacy():
                _k_bin_init_offsets()
            _k_bin_scatter()

        def metabolism(self, tick: int | None = None):
            """Run metabolism, gene cost, cell toxicity, ageing, and senescence deaths."""
            if tick is not None:
                st.tick[None] = int(tick)
            self.bin_agents()
            _k_cache_toxicity()
            # Reassociation folds (updated - total) - adjusted to zero and
            # defeats compensated sums. Scope strict arithmetic to this kernel
            # while leaving the caller's compile settings intact.
            fast_math = ti.cfg.fast_math
            try:
                ti.cfg.fast_math = False
                _k_metabolism(int(st.tick[None]))
            finally:
                ti.cfg.fast_math = fast_math
            self._sync_scalars()
            self._heat_f64 += float(np.sum(cell_heat.to_numpy(), dtype=np.float64))
            self._emitted_f64 += float(np.sum(cell_emitted.to_numpy(), dtype=np.float64))
            self._apply_scalars()

        def births(self, tick: int | None = None):
            """Run parent selection, mate finding, atomic free-list pop, and child creation."""
            if tick is not None:
                st.tick[None] = int(tick)
            self.init_free_list()
            self.bin_agents()
            _k_birth_snapshot()
            _k_clear_birth_heat()
            _k_births(int(st.tick[None]))
            self._sync_scalars()
            self._heat_f64 += float(birth_heat[None])
            self._apply_scalars()

        def step(self, tick: int | None = None):
            """Full life step on device: bin -> metab -> births -> bin.

            Unlike metabolism()/births() (which sync each stage to host for
            tests), this keeps all accounting on device and mirrors the
            scalars once: no .to_numpy() in the hot path.
            """
            if tick is not None:
                st.tick[None] = int(tick)
            else:
                st.tick[None] += 1
            cur_tick = int(st.tick[None])
            self.bin_agents()
            self.step_device(cur_tick)
            self._sync_scalars()
            self.bin_agents()

    engine = LifeEngine()
    engine.init_child_func = init_child
    engine.birth_alive = birth_alive
    engine.birth_heat = birth_heat
    engine.floor_stages = (("metab_device", _k_metab_device),
                           ("birth_prep", _k_birth_prep),
                           ("device_free", _k_device_free),
                           ("births", _k_births),
                           ("device_totals", _k_device_totals))
    engine.kernel_launches_per_tick = len(engine.floor_stages)
    # Stage handles for gpu/bench_floor.py (tick-taking stages need the arg).
    engine.stage_kernels = dict(metab_device=_k_metab_device,
                                birth_prep=_k_birth_prep,
                                device_free=_k_device_free,
                                births=_k_births,
                                device_totals=_k_device_totals,
                                bin_clear=_k_bin_clear,
                                bin_count=_k_bin_count,
                                bin_prefix=_k_bin_prefix_sum,
                                bin_scatter=_k_bin_scatter,
                                cache_toxicity=_k_cache_toxicity,
                                metabolism=_k_metabolism,
                                snapshot=_k_birth_snapshot,
                                clear_heat=_k_clear_birth_heat)
    return engine


# ---- Host Reference Utilities ----

def trait(genome_row: np.ndarray, g: int) -> float | int:
    """Linearly map byte gene to its trait range."""
    lo, hi = TRAIT_LO[g], TRAIT_HI[g]
    val = lo + (hi - lo) * float(genome_row[g]) / 255.0
    return int(np.floor(val + 0.5)) if g == G_PERCEPT else float(val)


def gene_cost(genome_rows: np.ndarray) -> np.ndarray:
    """Host evaluation of gene cost for a batch of genomes."""
    rows = np.asarray(genome_rows, dtype=np.float64) / 255.0
    weights = np.asarray(SCALED_WEIGHTS, dtype=np.float64)
    return (rows ** 2.5 @ weights).astype(np.float32)


def crossover_batch(g1: np.ndarray, g2: np.ndarray, n: int, seed: int = 1, tick: int = 1) -> np.ndarray:
    """Device crossover across n trials for statistical verification."""
    out = ti.field(ti.i32, shape=(n, N_GENES))
    g1_f = ti.field(ti.i32, shape=(N_GENES,))
    g2_f = ti.field(ti.i32, shape=(N_GENES,))
    g1_f.from_numpy(np.asarray(g1, dtype=np.int32))
    g2_f.from_numpy(np.asarray(g2, dtype=np.int32))

    @ti.kernel
    def _k_co(seed_val: ti.i32, tick_val: ti.i32):
        for i in range(n):
            for g in range(N_GENES):
                u1 = ti.cast(g1_f[g], ti.u32)
                u2 = ti.cast(g2_f[g], ti.u32)
                mask = rng.mix(seed_val, tick_val, i, STREAM_CROSSOVER + g) & ti.u32(0xFF)
                out[i, g] = ti.cast((u1 & mask) | (u2 & (~mask & ti.u32(0xFF))), ti.i32)

    _k_co(int(seed), int(tick))
    return out.to_numpy().astype(np.uint8)


def mutate_batch(g: np.ndarray, p: float, n: int, seed: int = 1, tick: int = 1) -> np.ndarray:
    """Device per-bit mutation across n trials for statistical verification."""
    out = ti.field(ti.i32, shape=(n, N_GENES))
    g_f = ti.field(ti.i32, shape=(N_GENES,))
    g_f.from_numpy(np.asarray(g, dtype=np.int32))
    p_f = float(p)

    @ti.kernel
    def _k_mut(seed_val: ti.i32, tick_val: ti.i32):
        for i in range(n):
            for g_idx in range(N_GENES):
                base = ti.cast(g_f[g_idx], ti.u32)
                for b in range(8):
                    r_bit = rng.uniform(seed_val, tick_val, i, STREAM_MUT + g_idx * 8 + b)
                    if r_bit < p_f:
                        base = base ^ (ti.u32(1) << b)
                out[i, g_idx] = ti.cast(base, ti.i32)

    _k_mut(int(seed), int(tick))
    return out.to_numpy().astype(np.uint8)
