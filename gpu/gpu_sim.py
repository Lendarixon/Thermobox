"""Integrated FULL-state simulator; step() never reads device memory on host.

Explicit synchronization is confined to construction, sync/snapshot, and array
exports. Baseline only: optional CPU layers are rejected instead of ignored.
"""
import copy
import os
from pathlib import Path

import numpy as np
import taichi as ti

from gpu import layout, k_ecology, k_life, k_decide, k_social, k_know, metrics_k
from gpu.tables import PropertyTables
from gpu.bridge import ChemistryBridge
from thermobox.contracts import AGENT_FIELDS, CELL_WASTE_SLOTS, P_STABILITY
from thermobox.contracts import G_FECUND
from thermobox.contracts import G_LEARN, G_MEMCAP, K_PROP, P_ENERGY_YIELD, PROP_DIM
from gpu.k_life import CHILD_ENDOWMENT, BIRTH_COST, REPRO_RESERVE, STREAM_FECUND
from gpu import rng
from thermobox.metrics import Metrics
from thermobox.sim import Sim


def init_backend():
    """CPU unless running as the locked child of scripts/gpu_run.py."""
    arch = 'cpu'
    if os.environ.get('THERMOBOX_GPU') == '1':
        from gpu.gpu_lock import LOCK
        owner = os.environ.get('THERMOBOX_LOCK_PID', '')
        if not owner or not Path(LOCK).exists() or Path(LOCK).read_text().strip() != owner:
            raise RuntimeError('GPU backend requires scripts/gpu_run.py and its held lock')
        arch = 'vulkan'
    layout.init(arch)
    return layout._INIT['arch']


class GpuSim:
    # Python @ti.kernel invocations, not compiled offload-task counts. Snapshot
    # reductions are outside step; compression adds one call every 32 ticks.
    kernel_counts = dict(ecology=6, bins=2, decide=3, chemistry_queue=3,
                         social=5, life=9, knowledge=5)

    def __init__(self, cfg, n_cap=None):
        self._initialize(Sim(self._checked_config(cfg, n_cap)))

    @staticmethod
    def _checked_config(cfg, n_cap=None):
        cap = cfg.max_agents if n_cap is None else int(n_cap)
        if cap < 1 or not 0 <= cfg.n_agents <= cap:
            raise ValueError('require 0 <= n_agents <= n_cap and n_cap > 0')
        if cfg.width < 1 or cfg.height < 1:
            raise ValueError('world dimensions must be positive')
        flags = ('geography', 'modifiers', 'matter_effects', 'info_channels',
                 'sexes', 'discovery_metrics', 'physics')
        if any(getattr(cfg, f, False) for f in flags):
            raise ValueError('GpuSim supports baseline only; optional layers are not ported')
        result = copy.copy(cfg)
        result.max_agents = cap
        return result

    @classmethod
    def from_cpu_sim(cls, sim, n_cap=None):
        """Copy a CPU checkpoint, including chemistry and conservation baselines."""
        cls._checked_config(sim.cfg, n_cap)
        obj = cls.__new__(cls)
        obj._initialize(sim, n_cap)
        return obj

    def _initialize(self, cpu, n_cap=None):
        self.cfg = self._checked_config(cpu.cfg, n_cap)
        cfg = self.cfg
        init_backend()
        self.tick = int(cpu.tick)
        self.decide_period = max(1, int(getattr(cfg, 'decide_period', 4)))
        self.chem = copy.deepcopy(cpu.chem)
        self.st = layout.GpuState(cfg.max_agents, cfg.width, cfg.height, cfg.n_elements)
        self.state = self.st
        if np.any(cpu.a['id'] >= 2 ** 31) or np.any(cpu.a['id'] < 0):
            raise ValueError('agent IDs must be nonnegative and fit the i32 GPU contract')
        if len(cpu.a['alive']) > cfg.max_agents and np.any(cpu.a['alive'][cfg.max_agents:]):
            raise ValueError('n_cap would truncate living agents')
        self.st.upload_agents(cpu.a, n=min(len(cpu.a['alive']), cfg.max_agents))
        self.st.upload_cells(cpu.eco)
        if hasattr(cpu.eco, 'roughness'):
            self.st.cells['roughness'].from_numpy(np.asarray(cpu.eco.roughness, np.float32))
        self.st.tick[None], self.st.seed[None] = self.tick, int(cfg.seed)
        counters = np.zeros(16, np.int32)
        counters[:5] = [np.count_nonzero(cpu.a['alive']), cpu.births, cpu.deaths,
                        cpu.violent_deaths, cpu.trades_total]
        self.st.counters.from_numpy(counters)
        scalars = np.zeros(16, np.float32)
        scalars[0], scalars[2], scalars[3] = cpu.energy_heat, cpu.eco.influx_total, cpu.eco.energy_in_total
        self.st.scalars.from_numpy(scalars)
        self._initial_mass = cpu._mass_initial
        self._initial_influx = cpu._influx_initial
        self._initial_energy = cpu._energy_boundary + cpu._initial_chemical
        self._sunlight = float(cpu.eco.sunlight)
        self.bio_cids = np.asarray(cpu.eco.bio_cids, np.int32).copy()
        maximum = int(getattr(cfg, 'gpu_max_compounds', max(65536, self.chem.n_compounds + 256)))
        self.tables = PropertyTables(maximum, self.chem)
        self.fields = self.tables.allocate_fields()
        self.st.tables = self.fields
        self.tables.upload(self.fields)
        self.atom_counts = ti.field(ti.f32, shape=(maximum, cfg.n_elements))
        self.features = ti.field(ti.f32, shape=(maximum, 8))
        self._counts_np = np.zeros(self.atom_counts.shape, np.float32)
        self._features_np = np.zeros(self.features.shape, np.float32)
        self._fill_auxiliary(0)
        self.atom_counts.from_numpy(self._counts_np)
        self.features.from_numpy(self._features_np)
        # Supply explicit CPU food mapping rather than k_ecology's standalone
        # abundance-selected food default. Every table is padded once.
        self.ecology = k_ecology.build(
            self.st, cfg, max_compounds=maximum, food_element=cpu.eco.food_element,
            bio_cids=self.bio_cids, bio_mass=cpu.eco.bio_mass,
            elem_mass=self.chem.elem_mass, exergy=self.chem.exergy_value(int(self.bio_cids[0])),
            atom_counts=self._counts_np, mass=self.tables.mass, tox=self.tables.tox,
            stability=self.tables.prop[:, P_STABILITY], sunlight=self._sunlight,
            regrowth_rate=cpu.eco.regrowth_rate, seed_rate=cpu.eco.seed_rate,
            diffusion_rate=cpu.eco.diffusion_rate)
        self.eco = self.ecology
        self.decide = k_decide.build(self.st, cfg, max_compounds=maximum,
                                    chem=self.chem, bio_cids=self.bio_cids,
                                    integrated_cadence=True)
        self.life = k_life.build(self.st, cfg, tox=self.fields['tox'],
                                 atom_counts=self._counts_np, exergy=self.fields['exergy'],
                                 deterministic_births=True)
        emit = self._make_emitter()
        self.social = k_social.build(self.st, cfg, prop=self.fields['prop'], mass=self.fields['mass'],
                                     features=self.features, atom_counts=self._counts_np, emit_func=emit)
        self.know = k_know.build(self.st, cfg)
        self.metrics_device = metrics_k.build(self.st)
        self.metrics = Metrics(cfg)
        self.bridge = ChemistryBridge(self, per_tick=int(getattr(cfg, 'gpu_reactions_per_tick', 64)),
                                      capacity=int(getattr(cfg, 'gpu_queue_capacity', 4096)))
        # Opt-in pool phase (default OFF): lump table + T_cell kernels.
        # Host chemistry sync (new-compound upload) happens in snapshot().
        self.pool = None
        if bool(getattr(cfg, 'pool_enable', False)):
            from gpu import k_pool
            self.pool = k_pool.build(self.st, cfg, chem=self.chem,
                                     seed=int(cfg.seed))
            self.kernel_counts['pool'] = self.pool.kernel_launches_per_tick
        self._build_kernels()
        self._build_birth_kernels()
        self.kernel_counts = dict(type(self).kernel_counts)
        self.kernel_counts['ecology'] = 2 + getattr(self.ecology, 'kernel_launches_per_tick', 4)
        self._bin_agents()
        self._last_sync = self.tick
        self._last_counters = counters.copy()
        self._last_snapshot = None
        self.snapshot(process_bridge=False)

    def _fill_auxiliary(self, start):
        for cid in range(start, self.chem.n_compounds):
            self._counts_np[cid] = np.bincount(self.chem.graph(cid)[0], minlength=self.cfg.n_elements)
            self._features_np[cid] = self.chem.features(cid)

    def refresh_tables(self):
        start = self.tables.filled
        if not self.tables.refresh(self.chem):
            return 0
        self._fill_auxiliary(start)
        self.tables.upload(self.fields)
        self.atom_counts.from_numpy(self._counts_np)
        self.features.from_numpy(self._features_np)
        self.decide.upload_tables(features=self._features_np, atom_counts=self._counts_np,
                                  exergy=self.tables.exergy)
        self.life.refresh_atom_counts(self._counts_np)
        fields = self.ecology.table_fields
        fields['atom_counts'].from_numpy(self._counts_np)
        fields['atom_sum'].from_numpy(self._counts_np.sum(axis=1))
        fields['tox'].from_numpy(self.tables.tox)
        fields['mass'].from_numpy(self.tables.mass)
        decay = np.exp(-.0002 - .0004 / (.1 + np.maximum(0, self.tables.prop[:, P_STABILITY])))
        fields['decay'].from_numpy(np.asarray(decay, np.float32))
        return self.tables.filled - start

    def _make_emitter(self):
        st, atoms, exergy = self.st, self.atom_counts, self.fields['exergy']
        E = self.cfg.n_elements

        @ti.func
        def emit(cell, cid, qty):
            # Callers own a whole cell; no row locks or per-slot CAS needed.
            slot, free = -1, -1
            for s in range(CELL_WASTE_SLOTS):
                if st.cells['waste_cid'][cell, s] == cid:
                    slot = s
                if free < 0 and (st.cells['waste_cid'][cell, s] < 0 or st.cells['waste_qty'][cell, s] <= 0):
                    free = s
            if slot < 0:
                slot = free
                if slot < 0:
                    slot = 0
                    for s in range(1, CELL_WASTE_SLOTS):
                        first = st.cells['waste_cid'][cell, s] < E
                        second = st.cells['waste_cid'][cell, slot] < E
                        if (first and not second) or (first == second and
                                st.cells['waste_qty'][cell, s] < st.cells['waste_qty'][cell, slot]):
                            slot = s
                    old, old_qty = st.cells['waste_cid'][cell, slot], st.cells['waste_qty'][cell, slot]
                    for e in range(E):
                        st.cells['stock'][cell, e] += atoms[old, e] * old_qty
                    ti.atomic_add(st.scalars[0], exergy[old] * old_qty)
                st.cells['waste_cid'][cell, slot] = cid
                st.cells['waste_qty'][cell, slot] = 0.0
            st.cells['waste_qty'][cell, slot] += qty
        return emit

    def _build_kernels(self):
        st, a, c = self.st, self.st.agents, self.st.cells
        n, C, E = st.n_cap, st.n_cells, st.n_elements
        ex = self.fields['exergy']
        bio0, bio1 = map(int, self.bio_cids)
        before = ti.field(ti.f32, shape=(C,))
        sunlight = self._sunlight
        bin_offsets = ti.field(ti.i32, shape=(C,))

        @ti.kernel
        def ecology_before(tick: ti.i32):
            st.tick[None] = tick
            for cell in range(C):
                value = c['bio'][cell, 0] * ex[bio0] + c['bio'][cell, 1] * ex[bio1]
                for s in range(CELL_WASTE_SLOTS):
                    cid = c['waste_cid'][cell, s]
                    if cid >= 0:
                        value += c['waste_qty'][cell, s] * ex[cid]
                before[cell] = value

        @ti.kernel
        def ecology_after():
            heat = 0.0
            for cell in range(C):
                value = c['bio'][cell, 0] * ex[bio0] + c['bio'][cell, 1] * ex[bio1]
                for s in range(CELL_WASTE_SLOTS):
                    cid = c['waste_cid'][cell, s]
                    if cid >= 0:
                        value += c['waste_qty'][cell, s] * ex[cid]
                heat += sunlight + before[cell] - value
            st.scalars[0] += heat
            st.scalars[3] += C * sunlight

        @ti.kernel
        def bin_agents():
            for cell in range(C + 1):
                st.cell_start[cell] = 0
            for i in range(n):
                if a['alive'][i] != 0:
                    cell = a['y'][i] * st.width + a['x'][i]
                    ti.atomic_add(st.cell_start[cell + 1], 1)
            for _ in range(1):
                for cell in range(C):
                    st.cell_start[cell + 1] += st.cell_start[cell]
                    bin_offsets[cell] = st.cell_start[cell]
                st.counters[0] = st.cell_start[C]
            for i in range(n):
                if a['alive'][i] != 0:
                    cell = a['y'][i] * st.width + a['x'][i]
                    slot = ti.atomic_add(bin_offsets[cell], 1)
                    st.cell_agents[slot] = i
            # Stable partner selection independent of atomic scatter order.
            for cell in range(C):
                start, end = st.cell_start[cell], st.cell_start[cell + 1]
                for p in range(start + 1, end):
                    value = st.cell_agents[p]
                    q = p
                    while q > start:
                        previous = st.cell_agents[q - 1]
                        if previous <= value:
                            break
                        st.cell_agents[q] = previous
                        q -= 1
                    st.cell_agents[q] = value

        self._ecology_before, self._ecology_after = ecology_before, ecology_after
        self._bin_kernel = bin_agents
        self._build_observation_kernel()

    def _bin_agents(self):
        self._bin_kernel()

    def _build_observation_kernel(self):
        st, a = self.st, self.st.agents
        observed_cid = self.decide.observed_cid
        features, props = self.features, self.fields['prop']
        base = self.cfg.base_metab

        @ti.kernel
        def learn(tick: ti.i32):
            ti.loop_config(block_dim=128)
            for i in range(st.n_cap):
                cid = observed_cid[i]
                if a['alive'][i] != 0 and cid >= 0:
                    learning = .2 + 1.8 * ti.cast(a['genome'][i, G_LEARN], ti.f32) / 255.0
                    norm = 0.0
                    for f in range(8):
                        norm += features[cid, f] ** 2
                    lr = .08 * learning / (1 + norm)
                    other = 1 + rng.randint(st.seed[None], tick, i, 1800, PROP_DIM - 1)
                    for head in range(2):
                        prop = P_ENERGY_YIELD if head == 0 else other
                        attention = k_know.need_attention(
                            ti.cast(a['genome'][i, G_MEMCAP], ti.f32) / 255.0,
                            a['energy'][i], a['health'][i], K_PROP, prop, base)
                        u = ti.max(1e-7, rng.uniform(st.seed[None], tick, i, 1801 + 2 * head))
                        v = rng.uniform(st.seed[None], tick, i, 1802 + 2 * head)
                        noise = ti.sqrt(-2 * ti.log(u)) * ti.cos(6.28318530718 * v)
                        truth = props[cid, prop]
                        value = truth + noise * (.08 + .2 * (1 - attention)) * ti.max(.1, ti.abs(truth))
                        predicted = a['l2_b'][i, prop]
                        for f in range(8):
                            predicted += a['l2_w'][i, prop, f] * features[cid, f]
                        delta = lr * (value - predicted)
                        a['l2_b'][i, prop] += delta
                        for f in range(8):
                            a['l2_w'][i, prop, f] += delta * features[cid, f]
                        start = k_know.slot_start(cid, K_PROP)
                        k_know.write_slot(a['m_kind'], a['m_subj'], a['m_val'], a['m_conf'],
                                         a['m_stamp'], a['m_src'], a['m_hops'], i, start,
                                         K_PROP, cid, ti.cast(prop, ti.f32), value, 0.0,
                                         attention, tick, a['id'][i], 0)
        self._learn_properties = learn

    def _build_birth_kernels(self):
        """Stable parallel allocation: tile ranks, short prefix, scatter, births.

        Avoid a serialized 200k-parent scan and contended global free-list pops.
        Parents and child slots get deterministic row ranks before any writes.
        """
        st, a, life = self.st, self.st.agents, self.life
        n, tile = st.n_cap, 256
        nt = (n + tile - 1) // tile
        free_counts = ti.field(ti.i32, shape=(nt + 1,))
        parent_counts = ti.field(ti.i32, shape=(nt + 1,))
        local_free = ti.field(ti.i32, shape=(n,))
        local_parent = ti.field(ti.i32, shape=(n,))
        child_slots = ti.field(ti.i32, shape=(n,))
        total_births = ti.field(ti.i32, shape=())
        base_id = ti.field(ti.i32, shape=())
        init_child = life.init_child_func
        base, day = self.cfg.base_metab, self.cfg.ticks_per_day
        free_len, next_id = life.free_len, life.next_id
        born_alive, birth_heat = life.birth_alive, life.birth_heat

        @ti.kernel
        def plan(tick: ti.i32):
            ti.loop_config(block_dim=128)
            for t in range(nt):
                nf, nb = 0, 0
                for i in range(t * tile, ti.min(n, (t + 1) * tile)):
                    local_free[i], local_parent[i] = -1, -1
                    if born_alive[i] == 0:
                        local_free[i] = nf
                        nf += 1
                    elif a['health'][i] > 0 and a['age_ticks'][i] >= 4 * day:
                        fecund = .5 + 1.5 * ti.cast(a['genome'][i, G_FECUND], ti.f32) / 255.0
                        threshold = (CHILD_ENDOWMENT + BIRTH_COST + REPRO_RESERVE / fecund) * base
                        if a['energy'][i] > ti.max(threshold, 55 * base):
                            if rng.uniform(st.seed[None], tick, i, STREAM_FECUND) < .006 * fecund:
                                local_parent[i] = nb
                                nb += 1
                free_counts[t + 1], parent_counts[t + 1] = nf, nb

        @ti.kernel
        def prefix():
            free_counts[0], parent_counts[0] = 0, 0
            ti.loop_config(serialize=True)
            for t in range(nt):
                free_counts[t + 1] += free_counts[t]
                parent_counts[t + 1] += parent_counts[t]
            total_births[None] = ti.min(free_counts[nt], parent_counts[nt])
            base_id[None] = next_id[None]
            if next_id[None] > 2147483647 - n:
                total_births[None] = 0
            free_len[None] = free_counts[nt] - total_births[None]

        @ti.kernel
        def scatter():
            ti.loop_config(block_dim=128)
            for i in range(n):
                rank = local_free[i]
                if rank >= 0:
                    child_slots[free_counts[i // tile] + rank] = i

        @ti.kernel
        def births(tick: ti.i32):
            ti.loop_config(block_dim=128)
            for i in range(n):
                if local_parent[i] >= 0:
                    rank = parent_counts[i // tile] + local_parent[i]
                    if rank < total_births[None]:
                        child = child_slots[free_counts[nt] - 1 - rank]
                        a['energy'][i] -= (CHILD_ENDOWMENT + BIRTH_COST) * base
                        ti.atomic_add(birth_heat[None], BIRTH_COST * base)
                        cell = a['y'][i] * st.width + a['x'][i]
                        mate = -1
                        for p in range(st.cell_start[cell], st.cell_start[cell + 1]):
                            candidate = st.cell_agents[p]
                            if mate < 0 and candidate != i and born_alive[candidate] != 0:
                                mate = candidate
                        init_child(i, mate, child, tick)
                        # Atomic ID reservation inside the standalone helper is
                        # retained for compatibility; replace its row assignment
                        # with the stable allocation rank after initialization.
                        a['id'][child] = base_id[None] + rank

        def run_births(tick):
            plan(tick)
            prefix()
            scatter()
            births(tick)
        self._births_device = run_births

    @property
    def launches_per_tick(self):
        return sum(self.kernel_counts.values())

    def step(self):
        """Enqueue one tick. No field reads, downloads, ti.sync, or host callbacks."""
        self.tick += 1
        self._ecology_before(self.tick)
        self.ecology._step()
        self._ecology_after()
        # Opt-in pool phase (default OFF): weathering/absorb/fire/diffuse.
        if self.pool is not None:
            self.pool.step_device(self.tick)
        # Ecology leaves agents unchanged: reuse final bins from the previous
        # tick (or construction) instead of counting/scattering a third time.
        self.decide.step_device(self.tick)
        self._learn_properties(self.tick)
        self.bridge.collect(self.tick)
        # Decisions can move; all cell-owned interactions need fresh bins.
        self._bin_agents()
        self.social.step_device(self.tick, self.cfg.seed)
        self.life.step_device(self.tick, births_hook=self._births_device)
        self._bin_agents()
        self.know.observe_places(tick=self.tick, seed=self.cfg.seed)
        self.know.exchange(tick=self.tick, seed=self.cfg.seed)
        if self.tick % 32 == 0:
            self.know.compress(tick=self.tick)

    def run(self, ticks, sync_every=24):
        if int(ticks) != ticks or ticks < 0 or int(sync_every) != sync_every or sync_every < 1:
            raise ValueError('ticks must be nonnegative and sync_every positive integers')
        rows = []
        for index in range(int(ticks)):
            self.step()
            if (index + 1) % sync_every == 0 or index + 1 == ticks:
                rows.append(self.snapshot())
        return rows

    def to_cpu_arrays(self):
        """Explicit synchronization; preserve CPU contract dtypes and all rows."""
        arrays = self.st.download_agents()
        return {name: value.astype(AGENT_FIELDS[name][0]) for name, value in arrays.items()}

    def _ledger(self, arrays, cells, scalars):
        m, ex = self.tables.mass.astype(np.float64), self.tables.exergy.astype(np.float64)
        total_mass = float(np.sum(cells['stock'].astype(np.float64) * self.chem.elem_mass))
        biomass_energy = float(np.sum(cells['bio'].astype(np.float64) * ex[self.bio_cids]))
        total_mass += float(np.sum(cells['bio'].astype(np.float64) * m[self.bio_cids]))
        chemical = biomass_energy
        for ids, qty in ((arrays['inv_cid'], arrays['inv_qty']), (cells['waste_cid'], cells['waste_qty'])):
            valid = ids >= 0
            total_mass += float(np.sum(qty[valid].astype(np.float64) * m[ids[valid]]))
            chemical += float(np.sum(qty[valid].astype(np.float64) * ex[ids[valid]]))
        agent_energy = float(arrays['energy'].sum(dtype=np.float64))
        stored = agent_energy + chemical
        pool_metrics = None
        if getattr(self, 'pool', None) is not None:
            # Opt-in only: pool lumps + atmospheric gas join ledger mass.
            # Pool tables start empty, so the baseline is unaffected.
            pool_metrics = self.pool.metrics()
            total_mass += pool_metrics['pool_mass']
            self._last_pool_metrics = pool_metrics
        influx = float(scalars[2]) - self._initial_influx
        absolute = total_mass - self._initial_mass - influx
        return dict(mass_total=total_mass, mass_initial=self._initial_mass, mass_influx=influx,
                    mass_drift=absolute / max(1.0, self._initial_mass + influx),
                    mass_drift_absolute=absolute, energy_in=float(scalars[3]),
                    energy_heat=float(scalars[0]), energy_stored=stored,
                    energy_balance_err=self._initial_energy + float(scalars[3]) - float(scalars[0]) - stored,
                    energy_agent=agent_energy, energy_biomass=biomass_energy,
                    energy_inventory_waste=chemical - biomass_energy)

    def snapshot(self, process_bridge=True):
        """Synchronize chemistry and scalar metrics; repeated calls are idempotent."""
        if process_bridge:
            self.bridge.sync()
        if self.pool is not None:
            # One host sync path for new compounds (tables + fire rows).
            self.pool.sync_new_compounds(self.chem, seed=self.tick)
        reduction = self.metrics_device.snapshot(tick=self.tick)
        # Ledger downloads only physical arrays; full memories/L2 are exported
        # exclusively by to_cpu_arrays(), never by periodic metrics.
        arrays = {k: self.st.agents[k].to_numpy() for k in ('energy', 'inv_cid', 'inv_qty')}
        cells = {k: self.st.cells[k].to_numpy() for k in ('stock', 'bio', 'waste_cid', 'waste_qty')}
        scalars = self.st.scalars.to_numpy()
        ledger = self._ledger(arrays, cells, scalars)
        counters = reduction['counters']
        self.births, self.deaths, self.violent_deaths, self.trades_total = map(int, counters[1:5])
        self.energy_heat = float(scalars[0])
        self.ecology.energy_in_total = float(scalars[3])
        waste_ids = cells['waste_cid']
        valid = waste_ids >= 0
        pollution = float(np.sum(cells['waste_qty'][valid].astype(np.float64)
                                 * self.tables.tox[waste_ids[valid]])) / self.st.n_cells
        row = dict(tick=self.tick, n_alive=reduction['n_alive'], alive=reduction['n_alive'],
                   births=self.births, deaths_total=self.deaths, violent_deaths=self.violent_deaths,
                   deaths=self.deaths, deaths_violence=self.violent_deaths,
                   trades=self.trades_total, deaths_violence_frac=self.violent_deaths / max(1, self.deaths),
                   energy_total=ledger['energy_stored'], gini_energy=reduction['gini_energy'],
                   mean_age=reduction['mean_age_alive'], n_compounds=self.chem.n_compounds,
                   interned_compounds=self.chem.n_compounds, chemistry_applied=self.bridge.applied,
                   pollution_index=pollution,
                   chemistry_dropped=int(self.bridge.dropped[None]), **ledger)
        if getattr(self, '_last_pool_metrics', None) is not None:
            row.update(self._last_pool_metrics)
            self._last_pool_metrics = None
        # CPU metric rows use an absolute residual; ledger() uses relative drift.
        row['mass_drift_relative'] = ledger['mass_drift']
        row['mass_drift'] = ledger['mass_drift_absolute']
        row['births_interval'] = int(counters[1] - self._last_counters[1])
        row['deaths_interval'] = int(counters[2] - self._last_counters[2])
        self._last_ledger = ledger
        if self.metrics.history and self.metrics.history[-1]['tick'] == self.tick:
            # Re-reading the same boundary must not erase interval counters.
            for key in ('births_interval', 'deaths_interval'):
                row[key] = self.metrics.history[-1][key]
            self.metrics.history[-1].update(row)
        else:
            self.metrics.history.append(row)
        self._last_counters, self._last_sync, self._last_snapshot = counters.copy(), self.tick, row
        return dict(row)

    sync = snapshot

    def ledger(self):
        self.snapshot()
        return dict(self._last_ledger)
