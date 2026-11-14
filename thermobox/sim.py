"""Headless integration of Thermobox's contract-owned modules.

Decisions use observed/remembered places and predicted properties. Resolution
uses physical truth. Quantities are molecules; free energy has no rest mass.
Ecology's recorded mineral influx is subtracted in the mass ledger.
"""
from __future__ import annotations

import pickle
import os
import time
from pathlib import Path

from .contracts import *
from . import inventory as inv, genetics, knowledge, violence
from .chem import Chem
from .ecology import Ecology, _store_kernel
from .market import Market
from .metrics import Metrics, EmergenceMetrics, ExchangeAudit, property_belief_metrics
from .opportunities import recipe_options, believed_yield


_MIX_C1 = np.uint64(0x9E3779B97F4A7C15)
_MIX_C2 = np.uint64(0xBF58476D1CE4E5B9)
_MIX_C3 = np.uint64(0x94D049BB133111EB)
_MIX_30 = np.uint64(30)
_MIX_27 = np.uint64(27)
_MIX_31 = np.uint64(31)
_MIX_32 = np.uint64(32)
_MIX_LO = np.uint64(0xFFFFFFFF)


_MISSING = object()


def _mix_key(key, part):
    """One SplitMix64 mixing step over uint64 arrays (wraps mod 2**64).

    Vectorised form of knowledge._keyed_normal's integer mixing, with the
    identical operation order; verified bit-identical on random inputs."""
    key = key + part + _MIX_C1
    key = ((key ^ (key >> _MIX_30)) * _MIX_C2)
    key = ((key ^ (key >> _MIX_27)) * _MIX_C3)
    return key ^ (key >> _MIX_31)


@knowledge.njit(cache=True)
def _learn_property_kernel(i, cid, props, feat, genome, l2_w, l2_b, kinds, subjects,
                           values, confidence, stamps, sources, hops, ids, tick, rng,
                           energy, health, base_metab):
    """Two noisy sensor heads, bounded writes and SGD without Python arrays."""
    learn = .2 + 1.8 * float(genome[i, G_LEARN]) / 255
    norm = 0.0
    for k in range(8):
        norm += float(feat[k]) * float(feat[k])
    lr = np.float32(.08 * learn / (1 + norm))
    other = int(rng.integers(1, PROP_DIM))
    for head in range(2):
        prop = P_ENERGY_YIELD if head == 0 else other
        attention = knowledge.need_attention(float(genome[i, G_MEMCAP]) / 255,
            energy[i], health[i], K_PROP, prop, base_metab)
        observed = float(props[prop]) + rng.normal(0, .08 + .2 * (1 - attention)) * max(.1, abs(float(props[prop])))
        predicted = float(l2_b[i, prop])
        for k in range(8):
            predicted += float(l2_w[i, prop, k]) * float(feat[k])
        step = float(lr) * (observed - predicted)
        for k in range(8):
            l2_w[i, prop, k] += step * float(feat[k])
        l2_b[i, prop] += step
        value = np.array([float(prop), observed, 0.0], dtype=np.float32)
        knowledge._write_slot(kinds, subjects, values, confidence, stamps, sources,
            hops, i, (hash((cid, K_PROP)) % MEM_SETS) * MEM_WAYS, K_PROP, cid,
            value, attention, tick, ids[i], 0)


@knowledge.njit(cache=True)
def _learn_properties_kernel(pairs, lookup, props, feats, genome, l2_w, l2_b,
                             kinds, subjects, values, confidence, stamps,
                             sources, hops, ids, tick, rng, energy, health, base_metab):
    """Keep the scalar observation/RNG order with one dispatcher call per batch."""
    for row in range(len(pairs)):
        _learn_property_kernel(pairs[row, 0], pairs[row, 1], props[lookup[row]],
            feats[lookup[row]], genome, l2_w, l2_b, kinds, subjects, values,
            confidence, stamps, sources, hops, ids, tick, rng, energy, health, base_metab)


@knowledge.njit(cache=True)
def _spoil_until_death(alive, start, dead, cids, quantities, ages, x, y, width,
                       rates, exergy, waste_cids, waste_qty, stock, atom_counts):
    heat = 0.0
    for pos in range(start, len(alive)):
        i = alive[pos]
        lost_cids = np.full(INV_SLOTS, -1, dtype=np.int32)
        lost_qty = np.zeros(INV_SLOTS, dtype=np.float64)
        used = 0
        for slot in range(INV_SLOTS):
            cid, qty = cids[i, slot], float(quantities[i, slot])
            if cid < 0 or qty <= 0:
                continue
            remaining = qty * rates[cid]
            quantities[i, slot] = remaining if remaining > 1e-9 else 0.0
            lost = qty - float(quantities[i, slot])
            target = -1
            for k in range(used):
                if lost_cids[k] == cid:
                    target = k
                    break
            if target < 0:
                target = used
                lost_cids[target] = cid
                used += 1
            lost_qty[target] += lost
            if quantities[i, slot] == 0:
                cids[i, slot], ages[i, slot] = -1, 0
            else:
                ages[i, slot] += np.float32(1)
        cell = int(y[i]) * width + int(x[i])
        for k in range(used):
            old, amount = _store_kernel(waste_cids, waste_qty, stock, atom_counts,
                                         cell, lost_cids[k], lost_qty[k])
            if old >= 0:
                heat += exergy[old] * amount
        if dead[pos]:
            return pos + 1, heat
    return len(alive), heat


@knowledge.njit(cache=True)
def _spoil_until_death_layered(alive, start, dead, cids, quantities, ages, x, y, width,
                               rates, exergy, waste_cids, waste_qty, stock, atom_counts,
                               spoil_mult):
    heat = 0.0
    for pos in range(start, len(alive)):
        i = alive[pos]
        lost_cids = np.full(INV_SLOTS, -1, dtype=np.int32)
        lost_qty = np.zeros(INV_SLOTS, dtype=np.float64)
        used = 0
        sm = float(spoil_mult[pos])
        for slot in range(INV_SLOTS):
            cid, qty = cids[i, slot], float(quantities[i, slot])
            if cid < 0 or qty <= 0:
                continue
            rate = rates[cid] ** sm if sm != 1.0 else rates[cid]
            remaining = qty * rate
            quantities[i, slot] = remaining if remaining > 1e-9 else 0.0
            lost = qty - float(quantities[i, slot])
            target = -1
            for k in range(used):
                if lost_cids[k] == cid:
                    target = k
                    break
            if target < 0:
                target = used
                lost_cids[target] = cid
                used += 1
            lost_qty[target] += lost
            if quantities[i, slot] == 0:
                cids[i, slot], ages[i, slot] = -1, 0
            else:
                ages[i, slot] += np.float32(1)
        cell = int(y[i]) * width + int(x[i])
        for k in range(used):
            old, amount = _store_kernel(waste_cids, waste_qty, stock, atom_counts,
                                         cell, lost_cids[k], lost_qty[k])
            if old >= 0:
                heat += exergy[old] * amount
        if dead[pos]:
            return pos + 1, heat
    return len(alive), heat


@knowledge.njit(cache=True)
def _knowledge_chunk(indices, start, offsets, members, alive, ids, x, y, width,
                     genome, energy, actions, players, kinds, subjects, values,
                     confidence, stamps, sources, hops, tick, rng):
    """Run serial social interactions until a Python repository needs service."""
    for row in range(start, len(indices)):
        i = indices[row]
        if not alive[i]:
            continue
        cell = int(y[i]) * width + int(x[i])
        begin, end = offsets[cell], offsets[cell + 1]
        own = -1
        for k in range(begin, end):
            if members[k] == i:
                own = k
                break
        size = end - begin - int(own >= 0)
        social = float(genome[i, G_SOCIAL]) / 255.0
        message_sender, message_count = -1, 0
        if size and (actions[i] == A_TELL or actions[i] == A_IMITATE or rng.random() < social * 0.1):
            chosen = int(rng.integers(0, size)) + begin
            if own >= 0 and chosen >= own:
                chosen += 1
            j = members[chosen]
            sender, receiver = (j, i) if actions[i] == A_IMITATE else (i, j)
            if sender == j and energy[j] <= energy[i]:
                continue
            subj = ids[sender]
            slot, _ = knowledge._best_slot(kinds, subjects, values, confidence, stamps,
                receiver, (hash((subj, K_TRUST)) % MEM_SETS) * MEM_WAYS, K_TRUST,
                subj, 0.0, tick, knowledge.DEFAULT_DECAY, False)
            trust = min(1.0, max(0.0, values[receiver, slot, 0])) if slot >= 0 else float(genome[receiver, G_TRUST]) / 255.0
            lie = 0.2 * (float(genome[sender, G_AGGR]) / 255.0) * (1 - float(genome[sender, G_TRUST]) / 255.0)
            count = knowledge._exchange_kernel(kinds, subjects, values, confidence,
                stamps, sources, hops, ids, sender, receiver, tick, rng, trust, lie)
            if sender == j:
                value = np.array([float(actions[j]), float(energy[j]), 0.0], dtype=np.float32)
                knowledge._write_slot(kinds, subjects, values, confidence, stamps, sources,
                    hops, i, (hash((ids[j], K_EPISODE)) % MEM_SETS) * MEM_WAYS,
                    K_EPISODE, ids[j], value, trust * 0.6, tick, ids[j], 1)
                recipe, strongest = -1, -1.0
                for s in range(MEM_SLOTS):
                    if kinds[j, s] == K_RECIPE and confidence[j, s] > strongest:
                        recipe, strongest = s, confidence[j, s]
                if recipe >= 0:
                    subj = int(subjects[j, recipe])
                    knowledge._write_slot(kinds, subjects, values, confidence, stamps, sources,
                        hops, i, (hash((subj, K_RECIPE)) % MEM_SETS) * MEM_WAYS,
                        K_RECIPE, subj, values[j, recipe].copy(), strongest * trust * 0.6,
                        tick, ids[j], int(hops[j, recipe]) + 1)
            if players[receiver] and count:
                message_sender, message_count = ids[sender], count
        repository = rng.random() < social * 0.15
        compress = False
        if tick % 32 == ids[i] % 32:
            # A repository query can append an episode and fill its set.
            # Recheck after that Python operation, not only before it.
            compress = repository
            for base in range(0, MEM_SLOTS, MEM_WAYS):
                homogeneous = True
                for s in range(base, base + MEM_WAYS):
                    if kinds[i, s] != K_EPISODE or subjects[i, s] != subjects[i, base]:
                        homogeneous = False
                        break
                if homogeneous:
                    compress = True
                    break
        if repository or compress or message_count:
            return row + 1, i, repository, compress, message_sender, message_count
    return len(indices), -1, False, False, -1, 0


class _Properties:
    """Per-tick read cache for modules repeatedly evaluating identical goods."""
    def __init__(self, chem):
        self.chem = chem
        self.cache = {}
        self._fingerprint = None

    def refresh(self):
        # Sim does not train property truth during a normal tick. Keep exact
        # immutable predictions until fit (or an overridden sensor) changes.
        method = self.chem.properties
        fingerprint = (getattr(method,'__func__',method),
                       tuple((k,v.tobytes()) for k,v in sorted(self.chem.prop_params.items())))
        if fingerprint != self._fingerprint:
            self.cache.clear()
            self._fingerprint = fingerprint

    def properties(self, cid):
        cid = int(cid)
        if cid not in self.cache:
            self.cache[cid] = self.chem.properties(cid)
        return self.cache[cid]

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "chem"), name)


class _SimMetrics(EmergenceMetrics):
    """Same adoption definition as Metrics, with batched population scans."""
    def _novelty(self, tick, a, alive):
        agent_ids = a['id'][alive]
        ids = set(int(x) for x in agent_ids)
        threshold = (len(ids) + 1) // 2
        cargo, quantities = a['inv_cid'][alive], a['inv_qty'][alive]
        kinds, subjects = a['m_kind'][alive], a['m_subj'][alive]
        valid = (np.isin(kinds, (K_PROP, K_CLASS, K_RECIPE))
                 & (a['m_conf'][alive] > 0) & (a['m_stamp'][alive] <= tick))
        inventory_rows, inventory_slots = np.nonzero(quantities > 0)
        memory_rows, memory_slots = np.nonzero(valid)
        pairs = np.concatenate((
            np.column_stack((cargo[inventory_rows, inventory_slots], agent_ids[inventory_rows])),
            np.column_stack((subjects[memory_rows, memory_slots], agent_ids[memory_rows]))))
        # Invert observed (compound, agent) pairs once, rather than scanning
        # every memory slot again for every discovered compound.
        for cid, agent_id in np.unique(pairs, axis=0):
            if cid in self._created and self._created[cid] <= tick:
                self.note_adoption(cid, agent_id, tick)
        for cid, created in self._created.items():
            if created > tick:
                continue
            times = sorted(max(created, t) for agent_id, t in self._adoptions.get(cid, {}).items()
                           if agent_id in ids and t <= tick)
            if cid not in self._spread and threshold and len(times) >= threshold:
                self._spread[cid] = times[threshold - 1] - created
        return float(np.mean(list(self._spread.values()))) if self._spread else 0.0


class Sim:
    # Hashes/actions and baseline passed-test parity verified; see body_batch reports.
    body_batch = os.environ.get('THERMOBOX_BODY_BATCH', '1') == '1'
    cell_parallel = os.environ.get('THERMOBOX_CELL_PARALLEL', '0') == '1'
    def __init__(self, cfg: WorldConfig, *, thermodynamics: str | None = None):
        if thermodynamics is None:
            thermodynamics = getattr(cfg, 'thermodynamics', 'legacy')
        if thermodynamics not in ("legacy", "formation"):
            raise ValueError("thermodynamics must be legacy or formation")
        if not 0 <= cfg.n_agents <= cfg.max_agents or cfg.max_agents < 1:
            raise ValueError("require 0 <= n_agents <= max_agents and max_agents > 0")
        if cfg.base_metab <= 0 or cfg.ticks_per_day <= 0:
            raise ValueError("metabolism and ticks_per_day must be positive")
        body_on = getattr(cfg, "body_model", "off") != "off"
        if getattr(cfg, "body_model", "off") not in ("off", "chnops_v1"):
            raise ValueError("unknown body_model")
        if body_on:
            if (thermodynamics != "formation" or cfg.chem_elements != "real"
                    or cfg.n_elements != 9 or cfg.decider != "energy"):
                raise ValueError("chnops_v1 requires formation, real, nine elements and energy decider")
            for flag in ("physics", "pool", "soil", "planet", "tribes", "modifiers",
                         "matter_effects", "info_channels", "sexes", "discovery_metrics"):
                if getattr(cfg, flag, False):
                    raise ValueError("chnops_v1 unsupported layer: " + flag)
        if thermodynamics == "formation":
            if bool(getattr(cfg, "physics", False)):
                raise ValueError("formation thermodynamics supports only non-physics mode")
            for flag in ("modifiers", "matter_effects",
                         "info_channels", "sexes", "discovery_metrics"):
                if bool(getattr(cfg, flag, False)):
                    raise ValueError("formation thermodynamics supports only the base CPU sim plus its one PoolLayer")
        self.thermodynamics = thermodynamics
        self.cfg = cfg
        self.decide_period = max(1, int(getattr(cfg, "decide_period", 4)))
        self.metric_every = max(1, int(getattr(cfg, "metric_every", 24)))
        self.rng = np.random.default_rng(cfg.seed)
        # Keep the standalone 12-atom default for existing callers. Sim's
        # graph size is constrained by matter, valence and paid energy flows.
        self.chem = Chem(cfg.seed, cfg.n_elements, max_atoms=None, physics=bool(getattr(cfg, 'physics', False)),
                         thermodynamics=thermodynamics,
                         barrier=str(getattr(cfg, "chem_barrier", "legacy")),
                         canonical=str(getattr(cfg, "chem_canonical", "legacy")),
                         elements=str(getattr(cfg, "chem_elements", "random")))
        self.eco = Ecology(cfg, self.chem, self.rng, thermodynamics=thermodynamics)
        # The ecology's abundance-selected dimer can have ZERO exergy (seed 1).
        # Select edible homodimers and keep its two-atom nutrient stoichiometry.
        foods = []
        for e in range(cfg.n_elements):
            for order in range(1, min(3, int(self.chem.elem_valence[e])) + 1):
                try:
                    foods.append(self.chem.intern((e, e), ((0, 1, order),)))
                except ValueError:
                    continue  # real elements: (pair, order) absent from the table
        if thermodynamics == "formation" and body_on:
            # Producer worlds: the atmospheric oxidant is the producer-emitted
            # dioxygen, and food is the derived producer-biomass compound
            # (thermobox/producers.py: solar-formable, maximal oxidation
            # energy per mass, edible), never an abundance homodimer.
            from . import producers as _producers
            self.chem.ox_cid = int(_producers.ensure_oxidant(self.chem))
            initial_metab, event_parcels = cfg.base_metab, 1.
            if cfg.geography:
                from .world_geo import load_world_scale, parcel_moles
                from .planet_gen import load_real_elements
                scale = load_world_scale()
                energy_unit = load_real_elements()['RT_kJ_per_mol'] * parcel_moles()
                initial_metab = scale['organism']['basal_kJ_day'] / cfg.ticks_per_day / energy_unit
                event_parcels = 1 / (scale['avogadro_per_mol'] * parcel_moles())
            winner, edible, ranking = _producers.search_food(
                self.chem, initial_metab, event_parcels=event_parcels)
            self.food_cids = [int(r["cid"]) for r in edible[:3]]
            food = int(winner["cid"])
            self.producer_food = {k: v for k, v in winner.items()}
        elif thermodynamics == "formation":
            # Select ox exactly as PoolLayer._seed_planet does, before food
            # selection, and expose it to Chem for contextual yield.
            import numpy as _np
            rarity = _np.asarray(self.chem.elem_rarity, dtype=_np.float64)
            ox_e = int(_np.argmax(rarity))
            ox_cid = self.chem.intern((ox_e, ox_e), ((0, 1, 1),))
            self.chem.ox_cid = ox_cid
            scored = []
            for c in foods:
                try:
                    y = float(self.chem.operational_yield(c))
                except Exception:
                    y = 0.0
                cap = float(self.eco.cap[:, self.chem.graph(c)[0][0]].mean())
                scored.append((y, cap, c))
            edible = [c for (y, cap, c) in scored if y > 0]
            if not edible:
                raise ValueError("unsupported initial ecosystem: no positive formation route for any food homodimer; "
                                 "refusing to force a fuel")
            edible_sorted = sorted(scored, key=lambda t: (-t[0], t[2]))
            self.food_cids = [c for (y, cap, c) in edible_sorted if y > 0][:3]
            food = max(edible_sorted, key=lambda t: t[0] * t[1])[2]
        else:
            edible = [c for c in foods if self.chem.exergy_value(c) > 0]
            if not edible:
                raise ValueError("seed has no edible biomass homodimer")
            self.food_cids = sorted(edible, key=lambda c: -self.chem.exergy_value(c))[:3]
            food = max(edible, key=lambda c: self.chem.exergy_value(c)
                       * float(self.eco.cap[:, self.chem.graph(c)[0][0]].mean()))
        self.food_cid = food
        self._properties = _Properties(self.chem)
        if thermodynamics == "formation" and body_on:
            # Producer biomass is inorganic carbon fixed into food; grazers
            # are removed (recycled on the first producer tick if residual).
            self.eco.food_element = _producers.carbon_index(self.chem)
        else:
            self.eco.food_element = self.chem.graph(food)[0][0]
        self.eco.bio_cids[:] = food
        self.eco.bio_mass[:] = self.chem.mass(food)
        # Start with an established edible community, rather than the old
        # abundance-selected seed population of a different element.
        self.eco.bio[:, 0] = 0.2 * self.eco.cap[:, self.eco.food_element]
        if thermodynamics == "formation" and body_on:
            self.eco.bio[:, 1] = 0.0
        else:
            self.eco.bio[:, 1] = 0.02 * self.eco.cap[:, self.eco.food_element]
        # Ambient contact is slower than digestion: stagger illuminated cells
        # without accumulating or reusing the unspent sunlight from past ticks.
        self.eco.reaction_stride = 16
        # Mineral/organic contact opens chemistry beyond the selected edible
        # dimer. Existing local stock and unused sunlight fund each reaction.
        self.eco.mineral_contact = .25
        self.a = alloc_agents(cfg.max_agents, body_model=getattr(cfg, "body_model", "off"))
        n = cfg.n_agents
        self.a["alive"][:n] = True
        self.a["id"][:n] = np.arange(1, n + 1)
        self.a["x"][:n] = self.rng.integers(cfg.width, size=n)
        self.a["y"][:n] = self.rng.integers(cfg.height, size=n)
        self.a["genome"][:n] = self.rng.triangular(16, 128, 240, (n, N_GENES)).astype(np.uint8)
        self.a["energy"][:n] = self.rng.uniform(55, 85, n) * cfg.base_metab
        self.a["health"][:n] = 1
        self.a["wealth_peak"][:n] = self.a["energy"][:n]
        # Weak priors, not a copy of the chemistry model.
        self.a["l2_b"][:n, P_ENERGY_YIELD] = 1
        self.a["l2_b"][:n, P_NUTRITION] = 0.5
        self.market = Market(self.chem, knowledge, self.rng, cfg.width)
        self.metrics = _SimMetrics(cfg)
        self.exchange_audit = ExchangeAudit()
        self.repos = [knowledge.Repo(64, 0.001)
                      for _ in range(((cfg.width + 7) // 8) * ((cfg.height + 7) // 8))]
        self.tick = 0
        self.events = []
        self.trades_window = []
        self._offers = {}
        self.births = self.deaths = self.violent_deaths = self.trades_total = 0
        self._window_births = self._window_deaths = self._window_violent = 0
        self.energy_heat = 0.0
        self._energy_boundary = float(self.a["energy"].sum(dtype=np.float64))
        self._initial_chemical = self._chemical_energy()
        self._initial_U = 0.0
        self._mass_initial = self._mass_total()
        self._influx_initial = self.eco.influx_total
        self._noted = set()
        for cid in set(self.food_cids + [food]):
            self._note(cid)
        self.player = None
        self.player_rules = []
        self._player_action = None
        self._player_dead = None
        self.messages = []
        self.active_limit = cfg.max_agents
        self.diurnal_cycle = bool(getattr(cfg, "diurnal_cycle", False))
        self._agent_target_x = np.full(int(cfg.max_agents), -1, dtype=np.int32)
        self._agent_target_y = np.full(int(cfg.max_agents), -1, dtype=np.int32)
        self.parents_pair = np.full((int(cfg.max_agents), 2), -1, dtype=np.int64)
        self.pedigree = {}
        for row in np.flatnonzero(self.a["alive"]):
            self.pedigree[int(self.a["id"][row])] = (-1, -1)
        self._budget_elapsed = 0.0
        self._budget_ticks = 0
        self.last_tps = 0.0
        self.decisions_total = 0
        self.decision_seconds = 0.0
        self.action_counts = np.zeros(N_ACTIONS, dtype=np.int64)
        self.reactions = []
        self.market.recipes = self.reactions
        self._build_layers()
        for layer in self.layers:
            layer.on_init()
        if body_on:
            # Producer ecology wiring (planet temperature/insolation when a
            # geography layer provides them, else uniform defaults).
            _producers.wire(self, food)
        if body_on:
            self._init_body()
        if getattr(cfg, "blocks", False):
            self._init_blocks()
        self.climate_state = None
        if getattr(cfg, "climate", False):
            self._init_climate()
        self._snapshot()

    # ---------------- primitive-block action programs (cfg.blocks) ----------------
    #
    # With `cfg.blocks` the fixed five-action list is replaced by evolved block
    # programs (thermobox/blocks.py): every agent carries a program of physical
    # primitives, executes up to DEFAULT_STEP_BUDGET of them per decision, pays each
    # one's physical price from its own energy store, and passes its program to its
    # children with mutation/crossover. Everything else in the engine is unchanged;
    # the flag is off by default and legacy checkpoints/hashes do not see it.

    def _init_blocks(self):
        """Attach the block VM, per-agent programs, the deposit state and the journal."""
        from . import blocks as B

        self.block_vm = B.BlockVM()
        self.block_state = B.BlockAgentState.create(int(self.cfg.max_agents),
                                                    default_program=B.build_founder_programs()["eval_body"])
        matter_layer = next((l for l in getattr(self, "layers", ())
                             if hasattr(l, "cm_cid") and hasattr(l, "cm_qty")), None)
        self.matter_state = B.MatterDepositState(self.eco.n_cells, int(self.cfg.max_agents),
                                                 matter_layer=matter_layer,
                                                 ambient_temp=float(getattr(self, "ambient_temp", 0.0)))
        self.block_stats = {
            "tick": int(self.tick),
            "generation": 0,
            "births": 0,
            "programs": {},
            "sequences": {},
            "opcodes": {name: 0 for name in B.B_OPS},
            "deposited_mass": 0.0,
            "deposited_cells": 0,
            "hot_cells": 0,
            "hot_mass": 0.0,
        }
        # Founder programs are the declared initial condition: the five legacy
        # actions as block programs, plus the portfolio calculation as a block.
        founders = B.build_founder_programs()
        alive = np.flatnonzero(self.a["alive"])
        names = list(founders)
        if alive.size:
            pick = alive % len(names)
            for k, name in enumerate(names):
                rows = alive[pick == k]
                if rows.size:
                    self.block_state.programs[rows] = founders[name]
        self.block_generation = np.zeros(int(self.cfg.max_agents), dtype=np.int32)
        self.block_parent = np.full(int(self.cfg.max_agents), -1, dtype=np.int64)
        self.block_founders = {name: B.program_signature(prog) for name, prog in founders.items()}
        self.block_founder_programs = founders
        self.block_decision_energy = float(B.block_energy_cost(B.B_OPS["EVAL"],
                                                               base_metab=float(self.cfg.base_metab)))
        self.block_heat_export = 0.0
        self._block_deposit_boundary = 0.0
        self._block_deposit_booked = 0.0
        self.block_ticks = 0
        self._block_log_tick()

    def _block_choose(self, idx):
        """Run every decider's program; returns the action dicts Sim.step resolves."""
        from . import blocks as B
        from .decide_energy import choose_body

        idx = np.asarray(idx, dtype=np.int32)
        if idx.size == 0:
            return {}
        self.block_state.ensure_capacity(int(self.a["alive"].shape[0]))
        self.matter_state.ensure_agent_capacity(int(self.a["alive"].shape[0]))
        energy_before = float(self.a["energy"][idx].astype(np.float64).sum())
        actions = self.block_vm.run_batch(self, self.block_state, self.matter_state, idx, eval_fn=choose_body)
        energy_after = float(self.a["energy"][idx].astype(np.float64).sum())
        # Instruction energy leaves the body as heat. It is already inside the
        # energy_boundary (which is the initial store), so it is booked as heat
        # exactly once -- the same convention as every other paid action.
        heat = float(getattr(self.block_vm, "last_batch_heat", max(0.0, energy_before - energy_after)))
        self.block_heat_export += heat
        self.energy_heat += heat
        for i in idx.tolist():
            prog = self.block_state.programs[i]
            for op in np.asarray(prog)[: B.active_length(prog), 0]:
                name = B.B_OP_NAMES.get(int(op))
                if name is not None:
                    self.block_stats["opcodes"][name] = self.block_stats["opcodes"].get(name, 0) + 1
        return actions

    def _block_inherit(self, child, parent, mate):
        """A newborn's program: its parent's, or a crossover of both parents, then mutated."""
        from . import blocks as B

        if parent is None or parent < 0:
            return
        prog = self.block_state.programs[int(parent)].copy()
        if mate is not None and mate >= 0 and int(mate) != int(parent):
            prog = B.crossover_programs(prog, self.block_state.programs[int(mate)], self.rng)
        prog = B.mutate_program(prog, self.rng)
        self.block_state.programs[int(child)] = prog
        self.block_state.regs[int(child)] = 0.0
        self.block_state.mem[int(child)] = 0.0
        self.block_state.subroutines[int(child)] = 0
        self.block_state.sub_lens[int(child)] = 0
        self.block_generation[int(child)] = self.block_generation[int(parent)] + 1
        self.block_parent[int(child)] = int(parent)

    def _block_after_step(self):
        """Per-tick block bookkeeping: deposits, combustion/cooling, journal."""
        from . import blocks as B

        self.block_ticks += 1
        self.matter_state.age_signals(int(self.tick))
        fired = self.matter_state.step_combustion_and_cooling(self.chem, self.rng)
        self.block_stats["combustions"] = self.block_stats.get("combustions", 0) + int(fired)
        if self.tick % max(1, int(self.metric_every)) == 0:
            self._block_log_tick()

    def _block_log_tick(self):
        """Record program and subsequence frequencies for this tick (the journal)."""
        from . import blocks as B

        alive = np.flatnonzero(self.a["alive"])
        programs: dict[str, int] = {}
        sequences: dict[str, int] = {}
        by_gen: dict[str, dict[str, int]] = {}
        for i in alive.tolist():
            prog = self.block_state.programs[i]
            sig = B.program_signature(prog)
            programs[sig] = programs.get(sig, 0) + 1
            gen = str(int(self.block_generation[i]))
            by_gen.setdefault(gen, {})
            by_gen[gen][sig] = by_gen[gen].get(sig, 0) + 1
            for seq in B.subsequence_counts(prog):
                name = B.sequence_name(seq)
                sequences[name] = sequences.get(name, 0) + 1
        mask = (self.matter_state.cm_cid >= 0) & (self.matter_state.cm_qty > 0.0)
        # When MatterLayer is attached it is already in self.layers (counted by
        # _mass_total and balanced by the ecology); only an unattached
        # MatterDepositState holds mass outside _mass_total().
        if self.matter_state.matter_layer is None:
            mass = float(self.matter_state.total_deposited_mass(self.chem))
            self._block_deposit_boundary -= mass - float(getattr(self, "_block_deposit_booked", 0.0))
            self._block_deposit_booked = mass
        cells = np.unique(np.nonzero(mask)[0]) if mask.any() else np.zeros(0, dtype=np.int64)
        temps = np.array([self.matter_state.cell_mean_temp(int(c)) for c in cells], dtype=np.float64) if cells.size else np.zeros(0)
        air = self.matter_state.cell_temp[cells] if cells.size else np.zeros(0)
        hot = temps > air + 1e-6 if temps.size else np.zeros(0, dtype=bool)
        self.block_stats.update(
            tick=int(self.tick),
            tick_temperatures={
                "air_mean": float(air.mean()) if air.size else 0.0,
                "deposit_mean": float(temps.mean()) if temps.size else 0.0,
                "deposit_max": float(temps.max()) if temps.size else 0.0,
            },
            generation=int(self.block_generation[alive].max()) if alive.size else 0,
            births=int(self.births),
            programs=dict(sorted(programs.items(), key=lambda kv: -kv[1])),
            sequences=dict(sorted(sequences.items(), key=lambda kv: -kv[1])),
            by_generation={g: dict(sorted(v.items(), key=lambda kv: -kv[1])) for g, v in sorted(by_gen.items(), key=lambda kv: int(kv[0]))},
            deposited_cells=int(cells.size),
            deposited_mass=float(self.matter_state.total_deposited_mass(self.chem)),
            hot_cells=int(hot.sum()) if hot.size else 0,
            hot_mass=float(sum(self.matter_state.cell_total_mass(int(c), self.chem) for c in cells[hot])) if hot.size else 0.0,
        )

    def block_stats_line(self):
        """One-line program journal, ready for a bridge RPC (the bridge is not touched here)."""
        import json as _json
        return _json.dumps(self.block_stats, sort_keys=True, ensure_ascii=False)

    def _init_body(self):
        """Load the documented envelope and reserve spawn atoms after geography."""
        import json
        from .body import birth_composition
        data = json.loads((Path(__file__).parent / 'data' / 'body_chnops_v1.json').read_text(encoding='utf-8'))
        self.body_profile = (data['id'], data['version'])
        self.body_profiles = np.zeros((2, MAX_ELEMENTS), dtype=np.float64)
        symbols = list(self.chem.element_symbols)
        for k, row in enumerate(data['CHON_endpoints']):
            for symbol, amount in zip(('C', 'H', 'O', 'N'), row):
                self.body_profiles[k, symbols.index(symbol)] = amount
        for symbol in ('P', 'S'):
            amount = ((data['dry_mass_reference'][symbol] / data['atomic_mass_reference'][symbol])
                      / (data['dry_mass_reference']['C'] / data['atomic_mass_reference']['C']))
            self.body_profiles[:, symbols.index(symbol)] = amount
        rt, atp = data['RT_kJ_per_mol'], data['ATP_hydrolysis_kJ_per_mol']
        self.body_k_syn = data['ATP_mol_per_dry_gram'] * atp / rt
        self.body_k_maint = data['ATP_maintenance_mol_per_gram_hour'] * atp / rt
        self.body_k_turn = data['turnover_per_hour']
        self.body_mass = np.zeros(MAX_ELEMENTS)
        self.body_mass[:self.cfg.n_elements] = self.chem.elem_mass
        if getattr(self.eco, 'physical_units', False):
            from .world_geo import load_world_scale, parcel_moles
            scale = load_world_scale()
            organism = scale['organism']
            from .planet_gen import load_real_elements
            physical_mass = {e['symbol']: e['mass'] for e in load_real_elements()['elements']}
            self.body_mass[:self.cfg.n_elements] = [physical_mass[s] for s in symbols]
            self.body_profiles[:] = 0
            for symbol, kg in organism['birth_element_kg'].items():
                e = symbols.index(symbol)
                self.body_profiles[:, e] = kg * 1000 / self.body_mass[e] / parcel_moles()
            # RT energy convention is already used by real-element chemistry.
            eunit = rt * parcel_moles()
            birth_g = float(self.body_profiles[0] @ self.body_mass) * parcel_moles()
            # Water is not dry biomass to be assembled using the ATP/gDW cost.
            dry_fraction = (organism['reference_mass_kg'] - organism['reference_water_kg']) / organism['reference_mass_kg']
            self.body_k_syn *= dry_fraction
            self.body_k_maint = organism['basal_kJ_day'] / (24 * rt * birth_g)
            protein_g = organism['birth_element_kg']['N'] * 1000 / organism['protein_nitrogen_mass_fraction']
            self.body_k_turn = (organism['protein_breakdown_g_kg_day'] * organism['reference_mass_kg'] /
                                protein_g / 24)
            self.body_work_scale = organism['basal_kJ_day'] / self.cfg.ticks_per_day / eunit / self.cfg.base_metab
            self.body_walk_work = (organism['walking_net_J_kg_m'] * sum(organism['birth_element_kg'].values()) *
                                   scale['cell_edge_m'] / (1000 * eunit))
            # A body stores free energy only up to its fat capacity (world data, see world_scale.json).
            self.body_energy_cap = organism['fat_mass_kg'] * 1000 * organism['fat_energy_kJ_per_g'] / eunit
            self.a['energy'] *= self.body_work_scale
            # Every energy-denominated action/observation must see the same
            # basal work, including exploration uncertainty in the decider.
            # This is measured BMR in RT*parcel units, not an inventory scale.
            self.cfg.base_metab = organism['basal_kJ_day'] / self.cfg.ticks_per_day / eunit
            self._energy_boundary = float(self.a['energy'].sum(dtype=np.float64))
            # Geography has replaced the old-cap biomass initial condition.
            # Its chemical reference must describe the actual initial world.
            self._initial_chemical = self._formation_H_total()
        self.body_rng = np.random.default_rng(np.random.SeedSequence([self.cfg.seed, 0x43484E4F]))
        alive = np.flatnonzero(self.a['alive'])
        genes = self.body_rng.integers(256, size=len(alive), dtype=np.uint8)
        births = np.array([birth_composition(int(g), self.body_profiles) for g in genes])
        if not len(alive):
            births = np.zeros((0, MAX_ELEMENTS))
        # Validate together on a copy, in stable row order, before any mutation.
        stocks = self.eco.stock.astype(np.float64)
        width, n_cells = self.cfg.width, self.eco.n_cells
        cx, cy = np.arange(n_cells) % width, np.arange(n_cells) // width
        geo = next((l for l in self.layers if hasattr(l, 'passable')), None)
        passable = (np.array([bool(geo.passable(int(x), int(y))) for x, y in zip(cx, cy)])
                    if geo is not None else np.ones(n_cells, dtype=bool))
        for i, b in zip(alive, births):
            cell = self._cell(i)
            need = b[:self.cfg.n_elements]
            if np.any(stocks[cell] < need):
                # An initial organism exists where its atoms are: the nearest passable cell (Manhattan,
                # ties by cell index) whose free stock covers its body. No RNG, no minted matter.
                ok = passable & np.all(stocks >= need, axis=1)
                if not ok.any():
                    short = int(np.flatnonzero(stocks[cell] < need)[0])
                    raise ValueError('body genesis shortage cell=%d element=%s (no passable cell holds a body of it)'
                                     % (cell, symbols[short]))
                dist = np.abs(cx - int(self.a['x'][i])) + np.abs(cy - int(self.a['y'][i]))
                cell = int(np.lexsort((np.arange(n_cells), np.where(ok, dist, np.iinfo(np.int64).max)))[0])
                self.a['x'][i], self.a['y'][i] = cell % width, cell // width
            stocks[cell] -= need
        # Reject the maximum demand of the actual initial cohort, including toxins.
        demand = self._body_work_batch(alive)
        fractions = self._body_turn_fractions(demand, births)
        if np.any(fractions >= 1):
            raise ValueError('body physiological step fraction must be less than one')
        self.eco.stock[:] = stocks
        self.a['body_gene'][alive] = genes
        self.a['body_birth'][alive] = births
        self.a['body'][alive] = births
        self.body_phi = np.zeros(len(self.a['alive']))
        self.body_limiting = np.full(len(self.a['alive']), -1, dtype=np.int16)
        self.body_step_work = np.zeros(len(self.a['alive']))
        if getattr(self.eco, 'physical_units', False):
            self.body_step_work[alive] = demand
        self.body_move_work = np.full(len(self.a['alive']), getattr(self, 'body_walk_work', 0.1 * self.cfg.base_metab))
        self.body_replacement = np.zeros(MAX_ELEMENTS)
        self.body_boundary = np.zeros(self.cfg.n_elements)
        self.body_trade_log, self.body_decision_times = [], []
        self.body_rejections = {}
        self.body_encounters = self.body_agent_ticks = 0
        self._body_route_cache = {}
        if not any(r['net'] > 0 for r in self._body_routes(self.food_cid)):
            raise ValueError('unsupported body chemistry: no positive net homodimer/contact cycle after activation')
        self._body_refresh(alive)
        if getattr(self.cfg, 'established_population', False):
            for i in alive:
                self._seed_body_history(int(i))
        self._mass_initial, self._influx_initial = self._mass_total(), self.eco.influx_total
        self._body_initial_elements = self._element_total()

    def _body_work_batch(self, indices):
        a = self.a
        g = a['genome'][indices].astype(np.float64) / 255
        cells = a['y'][indices].astype(int) * self.cfg.width + a['x'][indices]
        waste, amounts = self.eco.waste_cid, self.eco.waste_qty.astype(np.float64)
        toxins = np.zeros(self.chem.n_compounds)
        for c in np.unique(waste[waste >= 0]):
            toxins[c] = self._properties.properties(int(c))[P_TOXICITY]
        total = amounts.sum(axis=1)
        exposure = np.divide((toxins[np.maximum(waste, 0)] * amounts).sum(axis=1), total,
                             out=np.zeros_like(total), where=total > 0)[cells] * (1 - g[:, G_TOXRES])
        overhead_unit = self.cfg.base_metab if getattr(self.eco, 'physical_units', False) else 1.0
        return (self.cfg.base_metab * (0.7 + 0.6 * g[:, G_METAB])
                + overhead_unit * (genetics.gene_cost(a['genome'][indices]) + 0.1 * exposure)
                + .002 * np.maximum(0, a['energy'][indices] - 80 * self.cfg.base_metab))

    def _body_refresh(self, indices):
        b, ref = self.a['body'][indices], self.a['body_birth'][indices]
        ratios = np.divide(b, ref, out=np.full(b.shape, np.inf), where=ref > 0)
        self.body_phi[indices] = np.minimum(1, ratios.min(axis=1))
        self.body_limiting[indices] = ratios.argmin(axis=1)

    def _body_turn_fractions(self, demand, ref):
        """Per-tick turnover fraction. SI worlds have a physical tick (24 ticks = 1 day), so turnover is the
        measured rate times hours per tick, independent of how much energy the organism burns. Lab (non-SI)
        worlds keep the B1 demand-derived physiological clock."""
        if getattr(self.eco, 'physical_units', False):
            hours = 24.0 / float(self.cfg.ticks_per_day)
            return np.full(np.shape(demand), self.body_k_turn * hours, dtype=np.float64)
        return self.body_k_turn * demand / (self.body_k_maint * (ref @ self.body_mass))

    def _body_upkeep(self, alive, demand):
        """Batch mandatory E-vector turnover, with one indexed stock emission."""
        ref = self.a['body_birth'][alive]
        fractions = self._body_turn_fractions(demand, ref)
        if np.any(fractions >= 1):
            raise ValueError('body physiological step fraction must be less than one')
        if getattr(self.eco, 'physical_units', False):
            # The measured turnover rate is a fraction of the EXISTING pool per hour (first-order kinetics),
            # so the loss scales with what the body holds, not with its birth composition.
            loss = self.a['body'][alive] * fractions[:, None]
        else:
            loss = np.minimum(self.a['body'][alive], ref * fractions[:, None])
        self.a['body'][alive] -= loss
        cells = self.a['y'][alive].astype(int) * self.cfg.width + self.a['x'][alive]
        # Singleton atoms have H=0. No waste-slot congestion or cap clipping.
        deposits = np.zeros(self.eco.stock.shape, dtype=np.float64)
        np.add.at(deposits, cells, loss[:, :self.cfg.n_elements])
        self.eco.stock[:] = self.eco.stock.astype(np.float64) + deposits
        self.body_replacement += loss.sum(axis=0)
        self.body_step_work[alive] = demand
        self._body_refresh(alive)

    def _element_total(self):
        """Independent per-element census, including compound overflow and bodies."""
        self.eco._ensure_atom_counts()
        counts = self.eco._atom_counts.astype(np.float64)
        total = self.eco.stock.sum(axis=0, dtype=np.float64)
        total += self.eco.bio.sum(axis=0, dtype=np.float64) @ counts[self.eco.bio_cids]
        for cids, qty in ((self.a['inv_cid'], self.a['inv_qty']), (self.eco.waste_cid, self.eco.waste_qty)):
            good = cids >= 0
            amounts = np.bincount(cids[good], weights=qty[good].astype(np.float64), minlength=len(counts))
            total += amounts @ counts
        for (_, c), q in self.eco.overflow.items():
            total += counts[c] * q
        total += self.a['body'].sum(axis=0)[:self.cfg.n_elements]
        if getattr(self, "climate_state", None) is not None:
            total += self._climate_mass_and_elements()[1]
        return total

    def _body_boundary_step(self):
        """Record the ecology's explicit mineral boundary proposal by element.

        _regrow runs first in formation ecology. Match its float32 storage
        boundary, without using total-census changes to conceal internal errors.
        """
        if getattr(self.eco, 'physical_units', False):
            return  # finite reservoirs, no external mineral proposal
        stock, cap = self.eco.stock.astype(np.float64), self.eco.cap
        ratio = np.clip(np.divide(stock, cap, out=np.zeros_like(stock), where=cap > 0), 0, 1)
        limit = np.min(ratio[:, self.eco.limiting_elements], axis=2)
        growth = (self.eco.regrowth_rate * stock * (1 - ratio) * limit
                  + self.eco.seed_rate * cap * (1 - ratio))
        self.body_boundary += ((stock + growth).astype(np.float32).astype(np.float64) - stock).sum(axis=0)

    def _body_atoms(self, cid):
        cache = getattr(self, '_body_atom_cache', None)
        if cache is None:
            cache = self._body_atom_cache = {}
        if cid not in cache:
            cache[cid] = np.bincount(self.chem.graph(int(cid))[0], minlength=MAX_ELEMENTS).astype(np.float64)
        return cache[cid]

    def _body_census(self, i, cid, *, net=None, work=None):
        """Sensor/resolution adapter; an atom census never implies a known yield."""
        a = self.a
        slot, found = knowledge._census_slot(a['body_m_cid'][i], a['body_m_stamp'][i], int(cid))
        slot = int(slot)
        if not found:
            a['body_m_net'][i, slot] = 0
            a['body_m_work'][i, slot] = 0
            a['body_m_conf'][i, slot] = 0
            a['body_m_recipe'][i, slot] = -1
        a['body_m_cid'][i, slot] = cid
        a['body_m_atoms'][i, slot] = self._body_atoms(cid)
        if net is not None:
            a['body_m_recipe'][i, slot] = -1
            a['body_m_net'][i, slot], a['body_m_work'][i, slot] = net, work
            a['body_m_conf'][i, slot] = knowledge.need_attention(
                genetics.gene(a, i, G_MEMCAP), a['energy'][i], a['health'][i],
                K_PROP, P_ENERGY_YIELD, self.cfg.base_metab)
            a['body_m_stamp'][i, slot] = self.tick
        elif cid < self.cfg.n_elements:
            a['body_m_conf'][i, slot] = 1  # known zero-change intake primitive
            a['body_m_stamp'][i, slot] = self.tick

    def _observe_body(self, i):
        """Only current cell and one sampled visible cell cross the boundary."""
        a, E = self.a, self.cfg.n_elements
        cell = self._cell(i)
        radius = int(genetics.trait(a['genome'][i], G_PERCEPT))
        dx = int(self.rng.integers(-radius, radius + 1))
        dy = int(self.rng.integers(-(radius - abs(dx)), radius - abs(dx) + 1))
        x, y = int(a['x'][i]) + dx, int(a['y'][i]) + dy
        seen = [cell]
        if 0 <= x < self.cfg.width and 0 <= y < self.cfg.height and y * self.cfg.width + x != cell:
            seen.append(y * self.cfg.width + x)
        attention = knowledge.need_attention(genetics.gene(a, i, G_MEMCAP), a['energy'][i],
                                             a['health'][i], K_PLACE, -1, self.cfg.base_metab)
        # Inlined knowledge.mem_write for K_PLACE three-vectors: identical slot
        # selection, keyed noise and writes, without the generic validation and
        # dispatch overhead (22 writes per observed agent). Keyed noise for all
        # slots is computed in one vectorised pass (identical SplitMix64/log/cos
        # arithmetic), then applied in slot order.
        tick = self.tick
        attn = float(attention)
        noisy = attn != 1.0
        scale = (1.0 - attn) * 0.3 if noisy else 0.0
        move_work = self.body_move_work[i]
        bio, stock = self.eco.bio, self.eco.stock
        bio_cids = self.eco.bio_cids
        mk, ms, mv = a['m_kind'], a['m_subj'], a['m_val']
        mc, mt, msrc, mh = a['m_conf'], a['m_stamp'], a['m_src'], a['m_hops']
        # A repeated census of the same compound rewrites identical cid/atoms
        # evidence (the net=None path never refreshes confidence), so each
        # compound is censused once per observation; end state is unchanged.
        censused = set()
        n_slots = len(seen) * (E + 2)
        _subj = np.empty(n_slots, dtype=np.int64)
        _cid = np.empty(n_slots, dtype=np.int64)
        _qty = np.empty(n_slots, dtype=np.float64)
        k = 0
        for c in seen:
            base = c * (E + 2)
            for resource in range(E + 2):
                cid = int(bio_cids[resource]) if resource < 2 else resource - 2
                q = float(bio[c, resource]) if resource < 2 else float(stock[c, resource - 2])
                _subj[k], _cid[k], _qty[k] = base + resource, cid, q
                k += 1
        if noisy:
            key = np.full(n_slots, np.uint64(0x6A09E667F3BCC909))
            key = _mix_key(key, np.uint64(K_PLACE))
            key = _mix_key(key, _subj.astype(np.uint64))
            key = _mix_key(key, np.uint64(tick))
            key = _mix_key(key, np.uint64(0xFFFFFFFFFFFFFFFF))
            key = _mix_key(key, np.uint64(0))
            key = _mix_key(key, np.uint64(1))
            u = ((key >> np.uint64(32)).astype(np.float64) + 0.5) / 4294967296.0
            v = ((key & np.uint64(0xFFFFFFFF)).astype(np.float64) + 0.5) / 4294967296.0
            _noise = np.sqrt(-2.0 * np.log(u)) * np.cos(2.0 * np.pi * v)
        else:
            _noise = None
        for k in range(n_slots):
            subj, cid, q = int(_subj[k]), int(_cid[k]), float(_qty[k])
            if attn > 0:
                value = np.array((cid, q, move_work), dtype=np.float32)
                if noisy:
                    value[1] += scale * abs(float(value[1])) * float(_noise[k])
                start = (hash((subj, K_PLACE)) % MEM_SETS) * MEM_WAYS
                knowledge._write_slot(mk, ms, mv, mc, mt, msrc, mh, i, start,
                                      K_PLACE, subj, value, attn, tick, -1, 0)
            if cid not in censused:
                censused.add(cid)
                self._body_census(i, cid)
        for c in inv.contents(a, i):
            if c not in censused:
                censused.add(c)
                self._body_census(i, c)
        # Waste recovery is a current, transient sense; its census is identifiable.
        if not hasattr(self, 'body_seen_waste'):
            self.body_seen_waste = {}
        self.body_seen_waste[i] = (self.tick, [(int(c), float(q)) for c, q in
                                            zip(self.eco.waste_cid[cell], self.eco.waste_qty[cell]) if c >= 0 and q > 0])
        for c, _ in self.body_seen_waste[i][1]:
            if c not in censused:
                censused.add(c)
                self._body_census(i, c)
        return cell

    def _body_routes(self, cid):
        """Cache physical stoichiometry and elementary-event outcomes in resolution."""
        if cid in self._body_route_cache:
            return self._body_route_cache[cid]
        from .energy import required_work
        if cid < self.cfg.n_elements:
            routes = [Reaction({cid: 1}, {cid: 1}, 0., 0.)]
        else:
            routes = self.chem.contact_routes(cid, getattr(self.chem, 'ox_cid', None))
        result = []
        for r in routes:
            if r.consumes.get(cid, 0) <= 0:
                continue
            nutrient = (set(r.consumes) == {cid} and all(c < self.cfg.n_elements for c in r.produces))
            co = np.zeros(MAX_ELEMENTS)
            co_h = 0.
            for c, q in r.consumes.items():
                if c != cid:
                    co += q * self._body_atoms(c)
                    co_h += q * self.chem.formation_energy(c)
            # Preserve the prerequisite's atom-stock assembly. Endothermic
            # co-assembly is paid, exothermic co-assembly exports its heat.
            work = required_work(r.dG, r.barrier)
            outcome = self.chem.react(dict(r.consumes), r, work)
            if not outcome.ok:
                continue
            delivered = np.zeros(MAX_ELEMENTS)
            molecular = {}
            for c, q in r.produces.items():
                if c < self.cfg.n_elements:
                    delivered[c] += q
                else:
                    molecular[c] = q
            upfront = work + max(0., co_h)
            released, heat = outcome.released, outcome.heat + max(0., -co_h)
            net = released - upfront
            key = (tuple(sorted(r.consumes.items())), tuple(sorted(r.produces.items())))
            result.append(dict(rxn=r, key=key, nutrient=nutrient, cid=cid,
                               n=float(r.consumes[cid]), co=co, atoms=delivered,
                               molecular=molecular, work=upfront, net=net, heat=heat,
                               released=released, dh=float(r.dG) + co_h))
        result.sort(key=lambda r: (not r['nutrient'], r['key']))
        self._body_route_cache[cid] = result
        return result

    def _consume_body(self, i, d):
        """Atomic elementary-event intake on the finite no-pool formation path."""
        from .body import retain_atoms_trusted as retain_atoms
        from .body import reaction_account_trusted as reaction_account
        a, E = self.a, self.cfg.n_elements
        cid, requested = d.get('cid', self.food_cid), float(d.get('qty', 8))
        if (not isinstance(cid, (int, np.integer)) or not 0 <= cid < self.chem.n_compounds
                or not np.isfinite(requested) or requested <= 0):
            return
        cid = int(cid)
        have = float(inv.total_qty(a, i, cid))
        if have <= 0:
            return
        routes = self._body_routes(cid)
        if d.get('route') == 'nutrient':
            routes = [r for r in routes if r['nutrient']]
        elif 'body_recipe' in d:
            routes = [r for r in routes if r['key'] == self.body_recipes[int(d['body_recipe'])]['key']]
        else:
            # Resolution discovers a physically available contact; it does not
            # preload a chemistry oracle in the chooser. Highest signed work,
            # stable stoichiometric key on ties, same prerequisite selection.
            routes = sorted(routes, key=lambda r: (-r['net'] / r['n'], r['key']))
        cell, free = self._cell(i), float(a['energy'][i])
        selected = None
        for route in routes:
            # Preserve 4cbcc74's activation gate: fund the first elementary
            # chemical event, not a whole meal and not a free fractional spark.
            # A parcel is macroscopic amount of substance. In the SI world the
            # first elementary chemical event involves ONE molecule, not one
            # parcel. Batched work/release below remains per reaction extent.
            event = getattr(self.eco, 'reaction_event_parcels', 1.0)
            if free < route['work'] * event:
                continue
            co = route['co'][:E]
            cap = min(requested, have) / route['n']
            if (co > 0).any():
                cap = min(cap, float(np.min(self.eco.stock[cell, co > 0] / co[co > 0])))
            b = a['body'][i].copy()
            extent, energy, heat_total = 0., free, 0.
            while extent < cap:
                q = min(1., cap - extent)  # one elementary event, possibly fractional
                need = np.maximum(2 * a['body_birth'][i] - b, 0)
                # Assembly changes slope only where a required deficit fills.
                cuts = sorted({0., q, *(float(need[e] / route['atoms'][e]) for e in
                                      np.flatnonzero((need > 0) & (route['atoms'] > 0))
                                      if 0 < need[e] / route['atoms'][e] < q)})
                affordable = 0.
                for left, right in zip(cuts[:-1], cuts[1:]):
                    active = (need > route['atoms'] * left) & (route['atoms'] > 0)
                    slope = route['work'] + self.body_k_syn * float((route['atoms'] * active) @ self.body_mass)
                    at_left = route['work'] * left + self.body_k_syn * float(np.minimum(need, route['atoms'] * left) @ self.body_mass)
                    if energy < at_left:
                        break
                    affordable = right if slope == 0 else min(right, left + (energy - at_left) / slope)
                    if affordable < right:
                        break
                q = min(q, affordable)
                if q <= np.finfo(float).eps:
                    break
                kept, surplus, assembly = retain_atoms(b, 2 * a['body_birth'][i], q * route['atoms'], self.body_mass, self.body_k_syn)
                delta, heat = reaction_account(q * route['work'], q * route['released'], q * route['heat'], q * route['dh'], assembly)
                energy += delta
                b += kept
                heat_total += heat
                extent += q
                if q < 1 and extent < cap and energy <= 0:
                    break
            if extent > np.finfo(float).eps:
                selected = route, extent, b, energy, heat_total
                break
        if selected is None:
            self.body_rejections['intake_supply_or_work'] = self.body_rejections.get('intake_supply_or_work', 0) + 1
            return
        route, extent, b, energy, heat_total = selected
        cap = getattr(self, 'body_energy_cap', None)
        if cap is not None and energy > cap:
            # Assimilated energy beyond the body's storage capacity cannot be kept: it leaves as heat.
            heat_total += energy - cap
            energy = cap
        saved = {k: a[k][i].copy() for k in ('inv_cid', 'inv_qty', 'inv_age', 'body', 'energy')}
        old_stock = self.eco.stock[cell].copy()
        old_cids, old_qty = self.eco.waste_cid[cell].copy(), self.eco.waste_qty[cell].copy()
        # The try block below touches overflow only through _store, i.e. only
        # the selected route's molecular keys. Logging those entries restores
        # exactly what a full dict copy would, without copying 10k entries.
        old_overflow_keys = [(cell, int(c)) for c in route['molecular']]
        old_overflow_vals = [self.eco.overflow.get(k, _MISSING) for k in old_overflow_keys]
        try:
            removed = inv.remove(a, i, cid, route['n'] * extent)
            if not np.isclose(removed, route['n'] * extent, rtol=2e-7, atol=1e-12):
                raise ValueError('intake inventory changed')
            co_stock = old_stock.astype(np.float64) - extent * route['co'][:E]
            tolerance = 32 * np.finfo(float).eps * np.maximum(1, np.abs(old_stock))
            if np.any(co_stock < -tolerance):
                raise ValueError('intake co-reactant stock changed')
            self.eco.stock[cell] = np.maximum(0, co_stock)
            retained = b - a['body'][i]
            surplus = extent * route['atoms'] - retained
            self.eco.stock[cell] = self.eco.stock[cell].astype(np.float64) + np.maximum(0, surplus[:E])
            for c, q in route['molecular'].items():
                self.eco._store(cell, c, extent * q)
            a['body'][i], a['energy'][i] = b, energy
        except Exception:
            for k, value in saved.items():
                a[k][i] = value
            self.eco.stock[cell] = old_stock
            self.eco.waste_cid[cell], self.eco.waste_qty[cell] = old_cids, old_qty
            for k, v in zip(old_overflow_keys, old_overflow_vals):
                if v is _MISSING:
                    self.eco.overflow.pop(k, None)
                else:
                    self.eco.overflow[k] = v
            return
        # Account float32 energy storage rounding explicitly as exported work.
        self.energy_heat += heat_total + energy - float(a['energy'][i])
        self.exchange_audit.discard(int(a['id'][i]), cid, removed)
        if not hasattr(self, '_consumed_by_good'):
            self._consumed_by_good = {}
        self._consumed_by_good[cid] = self._consumed_by_good.get(cid, 0.) + removed
        self._record_body_intake(i, cid, route, free)
        self._body_refresh(np.array([i]))
        self._event('body_intake', i, dict(cid=cid, extent=extent, route='nutrient' if route['nutrient'] else 'energy',
                                         net_energy=float(a['energy'][i]) - free, retained=retained.tolist()))
        return cid

    def _seed_body_history(self, i):
        """Established-cohort past meal; no present matter/energy transfer.

        Use resolution's route order and this organism's genesis affordability.
        Only the common observation adapter writes the inherited evidence.
        """
        self._body_census(i, self.food_cid)
        event = getattr(self.eco, 'reaction_event_parcels', 1.0)
        routes = sorted(self._body_routes(self.food_cid), key=lambda r: (-r['net']/r['n'], r['key']))
        for route in routes:
            if route['work'] * event <= float(self.a['energy'][i]):
                self._record_body_intake(i, self.food_cid, route, float(self.a['energy'][i]), inherited=True)
                break

    def _record_body_intake(self, i, cid, route, free, *, inherited=False):
        """Common uncensored census and signed intake-route observation path."""
        a = self.a
        self._body_census(i, cid)
        if route['nutrient']:
            self._body_census(i, cid, net=route['net'] / route['n'], work=route['work'] / route['n'])
            if inherited:
                slot = int(np.flatnonzero(a['body_m_cid'][i] == cid)[0])
                a['body_m_conf'][i, slot] *= 0.6  # reproduce_body confidence
        else:
            if not hasattr(self, 'body_recipes'):
                self.body_recipes = []
            matches = [k for k, r in enumerate(self.body_recipes) if r['key'] == route['key'] and r['cid'] == cid]
            rid = matches[0] if matches else len(self.body_recipes)
            if not matches:
                # Only observed stoichiometry enters the public categorical book.
                self.body_recipes.append({k: route[k] for k in ('key', 'cid', 'n', 'co', 'atoms')})
            attention = knowledge.need_attention(genetics.gene(a, i, G_MEMCAP), free, a['health'][i],
                                                 K_PROP, P_ENERGY_YIELD, self.cfg.base_metab)
            knowledge.mem_write(a, i, K_RECIPE, rid, (rid, route['net'], route['work']), 1., self.tick, attn=attention)
            # One witnessed intake record, in the existing bounded body cache.
            # A route tag distinguishes its products/co-inputs from atomization;
            # the uncensored input census alone must never imply free nutrients.
            slot = int(np.flatnonzero(a['body_m_cid'][i] == cid)[0])
            a['body_m_recipe'][i, slot] = rid
            a['body_m_net'][i, slot] = route['net']/route['n']
            a['body_m_work'][i, slot] = route['work']/route['n']
            a['body_m_conf'][i, slot] = attention * (0.6 if inherited else 1.)
            a['body_m_stamp'][i, slot] = self.tick
            if inherited:
                slots = (a['m_kind'][i] == K_RECIPE) & (a['m_subj'][i] == rid)
                a['m_conf'][i, slots] *= 0.6  # same attenuation as child inheritance
                a['m_hops'][i, slots] = 1

    def _build_layers(self):
        self.layers = []
        specs = [
            ("geography", ["thermobox.world_geo", "world_geo", ".world_geo"], "GeographyLayer"),
            ("modifiers", ["world_mod", "thermobox.world_mod", ".world_mod"], "ModifiersLayer"),
            ("matter_effects", ["world_matter", "thermobox.world_matter", ".world_matter"], "MatterLayer"),
            ("sexes", ["world_social", "thermobox.world_social", ".world_social"], "SocialLayer"),
            ("discovery_metrics", ["world_disc", "thermobox.world_disc", ".world_disc"], "DiscoveryLayer"),
            ("info_channels", ["world_info", "thermobox.world_info", ".world_info"], "InfoLayer"),
            ("physics", ["world_phys", "thermobox.world_phys", ".world_phys"], "PhysicsLayer"),
            ("pool", ["thermobox.world_pool", "world_pool", ".world_pool"], "PoolLayer"),
            ("soil", ["thermobox.world_soil", "world_soil", ".world_soil"], "SoilLayer"),
            ("planet", ["thermobox.world_planet", "world_planet", ".world_planet"], "PlanetLayer"),
            ("tribes", ["thermobox.world_tribes", "world_tribes", ".world_tribes"], "TribeLayer"),
        ]
        import importlib
        for flag, mod_names, cls_name in specs:
            if getattr(self.cfg, flag, False):
                cls = None
                for mod_name in mod_names:
                    try:
                        mod = importlib.import_module(mod_name, package=__package__)
                        cls = getattr(mod, cls_name, None)
                        if cls is not None:
                            break
                    except Exception:
                        pass
                if cls is None:
                    raise ImportError("unknown/broken layer flag: %s" % flag)
                if flag == "pool":
                    self.layers.append(cls(self, K=getattr(self.cfg, "pool_K", 8)))
                else:
                    self.layers.append(cls(self))

    def _trait(self, name: str, base_array, idx):
        if not getattr(self, "layers", None):
            return base_array
        is_scalar = isinstance(idx, (int, np.integer))
        idx_arr = np.array([idx], dtype=np.int64) if is_scalar else np.asarray(idx, dtype=np.int64)
        mult = np.ones(len(idx_arr), dtype=np.float32)
        for layer in self.layers:
            m = layer.trait_multiplier(name, idx_arr)
            mult = mult * np.asarray(m, dtype=np.float32)
        if is_scalar:
            return base_array * float(mult[0])
        return base_array * mult

    def _cell(self, i):
        return int(self.a["y"][i]) * self.cfg.width + int(self.a["x"][i])

    def _event(self, kind, i, detail=None, **extra):
        self.events.append(dict(tick=self.tick, type=kind, agent=int(self.a["id"][i]),
                                detail={} if detail is None else detail, **extra))
        if len(self.events) > 5000:
            del self.events[:len(self.events) - 5000]

    def _note(self, cid, i=None):
        if cid not in self._noted:
            self._noted.add(cid)
            self.metrics.note_new_class(cid, self.tick)
        if i is not None:
            self.metrics.note_adoption(cid, int(self.a["id"][i]), self.tick)

    def _mass_array(self):
        """Per-compound masses; masses never change, so extend the cache."""
        n = self.chem.n_compounds
        cache = self.__dict__.get('_mass_array_cache')
        if cache is None:
            cache = self.__dict__['_mass_array_cache'] = np.array(
                [self.chem.mass(c) for c in range(n)])
        elif len(cache) < n:
            cache = np.concatenate((cache, np.array(
                [self.chem.mass(c) for c in range(len(cache), n)])))
            self.__dict__['_mass_array_cache'] = cache
        return cache

    def _formation_array(self):
        """Per-compound formation energies; immutable, so extend the cache."""
        n = self.chem.n_compounds
        cache = self.__dict__.get('_formation_array_cache')
        if cache is None:
            cache = self.__dict__['_formation_array_cache'] = np.array(
                [float(self.chem.formation_energy(c)) for c in range(n)],
                dtype=np.float64)
        elif len(cache) < n:
            cache = np.concatenate((cache, np.array(
                [float(self.chem.formation_energy(c)) for c in range(len(cache), n)],
                dtype=np.float64)))
            self.__dict__['_formation_array_cache'] = cache
        return cache

    def _mass_total(self):
        cids = self.a["inv_cid"]
        valid = cids >= 0
        masses = self._mass_array()
        total = self.eco.total_mass() + float(np.sum(
            self.a["inv_qty"][valid].astype(np.float64) * masses[cids[valid]]))
        if 'body' in self.a:
            total += float(self.a['body'].sum(axis=0)[:self.cfg.n_elements] @ self.chem.elem_mass)
        for layer in getattr(self, "layers", []):
            total += float(layer.mass_total())
        if getattr(self, "climate_state", None) is not None:
            total += self._climate_mass_and_elements()[0]
        return total

    def _pool_layer(self):
        for layer in getattr(self, "layers", []):
            if getattr(layer, "name", "") == "pool":
                return layer
        return None

    def _chemical_energy(self):
        """Available chemical exergy, including unharvested biomass."""
        if getattr(self, "thermodynamics", "legacy") == "formation":
            return self._formation_H_total()
        result = float(np.sum(self.eco.bio.astype(np.float64) * np.array(
            [self.chem.exergy_value(int(c)) for c in self.eco.bio_cids])))
        for cids, qty in ((self.a["inv_cid"], self.a["inv_qty"]),
                          (self.eco.waste_cid, self.eco.waste_qty)):
            for cid in np.unique(cids):
                if cid >= 0:
                    result += self.chem.exergy_value(int(cid)) * float(qty[cids == cid].sum(dtype=np.float64))
        return result

    def _formation_H_total(self):
        import numpy as np
        chem = self.chem
        try:
            H = self._formation_array()
        except Exception:
            return 0.0
        total = 0.0
        bio = self.eco.bio.astype(np.float64)
        for k in range(2):
            try:
                total += float(bio[:, k].sum()) * float(H[int(self.eco.bio_cids[k])])
            except Exception:
                pass
        for cids, qty in ((self.a["inv_cid"], self.a["inv_qty"]),
                          (self.eco.waste_cid, self.eco.waste_qty)):
            c = np.asarray(cids)
            q = np.asarray(qty, dtype=np.float64)
            valid = (c >= 0) & (c < len(H))
            if np.any(valid):
                total += float((H[c[valid]] * q[valid]).sum(dtype=np.float64))
        total += float(self.eco.overflow_H())
        pool = self._pool_layer()
        if pool is not None:
            try:
                total += float(pool.pool_H_total())
                total += float(getattr(pool, "_atm_H", 0.0))
            except Exception:
                pass
        return float(total)

    def _formation_U_total(self):
        pool = self._pool_layer()
        if pool is None:
            return 0.0
        try:
            if hasattr(pool, "heat_total"):
                return float(pool.heat_total())
            return float(np.asarray(pool.U, dtype=np.float64).sum())
        except Exception:
            try:
                C = np.asarray(pool._cell_C(), dtype=np.float64)
                return float((np.asarray(pool.T_cell, dtype=np.float64) * C).sum())
            except Exception:
                try:
                    return float(np.asarray(pool.T_cell, dtype=np.float64).sum() * float(pool.heat_cap))
                except Exception:
                    return 0.0

    def ledger(self):
        if getattr(self, "thermodynamics", "legacy") == "formation":
            mass = self._mass_total()
            expected = (self._mass_initial + self.eco.influx_total - self._influx_initial
                        + float(getattr(self, "_block_deposit_boundary", 0.0)))
            H = self._formation_H_total()
            U = self._formation_U_total()
            stored = float(self.a["energy"].sum(dtype=np.float64)) + H + U
            exported = float(self.energy_heat) + float(getattr(self.eco, "_formation_export", 0.0))
            pool = self._pool_layer()
            if pool is not None:
                try:
                    exported += float(getattr(pool, "_bath_exchange", 0.0))
                except Exception:
                    pass
            result = dict(mass_total=mass, mass_initial=self._mass_initial,
                        mass_influx=self.eco.influx_total - self._influx_initial,
                        mass_drift=(mass - expected) / max(1.0, expected),
                        mass_drift_absolute=mass - expected,
                        energy_in=float(self.eco.energy_in_total), energy_heat=exported,
                        energy_stored=stored,
                        energy_balance_err=self._energy_boundary + self._initial_chemical
                        + float(getattr(self, "_initial_U", 0.0)) + self.eco.energy_in_total - exported - stored)
            if 'body' in self.a and hasattr(self, '_body_initial_elements'):
                expected_atoms = self._body_initial_elements + self.body_boundary
                if getattr(self, "_block_deposit_boundary", 0.0):
                    # Deposited matter is held by the MatterLayer, outside the census;
                    # book its mass as an explicit boundary (one element-agnostic total).
                    expected_atoms = expected_atoms + float(self._block_deposit_boundary) / max(1, self.cfg.n_elements)
                element_total = self._element_total()
                error = element_total - expected_atoms
                result.update(element_total=element_total.tolist(),
                              element_boundary=self.body_boundary.tolist(),
                              element_error=error.tolist(),
                              element_relative_error=(error / np.maximum(1, expected_atoms)).tolist())
            return result
        mass = self._mass_total()
        expected = self._mass_initial + self.eco.influx_total - self._influx_initial
        stored = float(self.a["energy"].sum(dtype=np.float64)) + self._chemical_energy()
        return dict(mass_total=mass, mass_initial=self._mass_initial,
                    mass_influx=self.eco.influx_total - self._influx_initial,
                    mass_drift=(mass - expected) / max(1.0, expected),
                    mass_drift_absolute=mass - expected,
                    energy_in=float(self.eco.energy_in_total), energy_heat=self.energy_heat,
                    energy_stored=stored,
                    energy_balance_err=self._energy_boundary + self._initial_chemical
                    + self.eco.energy_in_total - self.energy_heat - stored)

    def _pay(self, i, cost):
        before = float(self.a["energy"][i])
        self.a["energy"][i] = max(0.0, before - max(0.0, cost))
        paid = before - float(self.a["energy"][i])
        self.energy_heat += paid
        return paid

    def _put(self, i, cid, qty, age=0.0):
        room = max(0.0, genetics.trait(self.a["genome"][i], G_CARRY)
                   - float(self.a["inv_qty"][i].sum(dtype=np.float64)))
        stored = inv.add(self.a, i, cid, min(room, qty), age)
        if qty > stored:
            self._emit(self._cell(i), cid, qty - stored)
        if stored:
            self._note(cid, i)

    def _emit(self, cell, cid, qty):
        # Overflow mineralization preserves atoms but dissipates bond exergy.
        old, old_qty = self.eco._store(cell, cid, qty)
        if old >= 0:
            self.energy_heat += self.chem.exergy_value(old) * old_qty
        return qty

    def _spoil_and_deaths(self, alive, old_death):
        """Batch spoilage until each death, preserving emission/drop order."""
        if getattr(self, "thermodynamics", "legacy") == "formation":
            return self._spoil_and_deaths_formation(alive, old_death)
        a = self.a
        cids = a['inv_cid'][alive]
        valid = (cids >= 0) & (a['inv_qty'][alive] > 0)
        rates = np.ones(self.chem.n_compounds, dtype=np.float64)
        for cid in np.unique(cids[valid]):
            stability = max(0.0, float(self._properties.properties(cid)[P_STABILITY]))
            rates[cid] = np.exp(-0.01 / (0.1 + stability))
        exergy = np.maximum(0, -np.asarray(self.chem._energies, dtype=np.float64))
        self.eco._ensure_atom_counts()
        skip_death = any(l.replace_death_rules() for l in getattr(self, "layers", []))
        if skip_death:
            dead = np.zeros(len(alive), dtype=bool)
        else:
            dead = (a['energy'][alive] <= 0) | (a['health'][alive] <= 0) | old_death
        start = 0
        if not getattr(self, "layers", None):
            while start < len(alive):
                start, heat = _spoil_until_death(alive, start, dead, a['inv_cid'], a['inv_qty'],
                    a['inv_age'], a['x'], a['y'], self.cfg.width, rates, exergy,
                    self.eco.waste_cid, self.eco.waste_qty, self.eco.stock, self.eco._atom_counts)
                self.energy_heat += heat
                if dead[start - 1]:
                    i = alive[start - 1]
                    self._die(i, 'starve' if a['energy'][i] <= 0 else 'toxin' if a['health'][i] <= 0 else 'age')
        else:
            spoil_mult = np.ones(len(alive), dtype=np.float64)
            for layer in self.layers:
                spoil_mult *= np.asarray(layer.spoilage_multiplier(alive), dtype=np.float64)
            while start < len(alive):
                start, heat = _spoil_until_death_layered(alive, start, dead, a['inv_cid'], a['inv_qty'],
                    a['inv_age'], a['x'], a['y'], self.cfg.width, rates, exergy,
                    self.eco.waste_cid, self.eco.waste_qty, self.eco.stock, self.eco._atom_counts,
                    spoil_mult)
                self.energy_heat += heat
                if dead[start - 1]:
                    i = alive[start - 1]
                    self._die(i, 'starve' if a['energy'][i] <= 0 else 'toxin' if a['health'][i] <= 0 else 'age')
        self.exchange_audit.reconcile(a, rates)

    def _spoil_and_deaths_formation(self, alive, old_death):
        """Formation-mode spoilage: same cid into waste, no numba exergy kernel."""
        import numpy as np
        a = self.a
        cids = a['inv_cid'][alive]
        valid = (cids >= 0) & (a['inv_qty'][alive] > 0)
        rates = np.ones(self.chem.n_compounds, dtype=np.float64)
        for cid in np.unique(cids[valid]):
            stability = max(0.0, float(self._properties.properties(int(cid))[P_STABILITY]))
            rates[int(cid)] = np.exp(-0.01 / (0.1 + stability))
        skip_death = any(l.replace_death_rules() for l in getattr(self, "layers", []))
        if 'body' in a:
            return self._body_spoil_deaths(alive, old_death, rates)
        if skip_death:
            dead = np.zeros(len(alive), dtype=bool)
        else:
            dead = (a['energy'][alive] <= 0) | (a['health'][alive] <= 0) | old_death
        if getattr(self, "layers", None):
            spoil_mult = np.ones(len(alive), dtype=np.float64)
            for layer in self.layers:
                spoil_mult *= np.asarray(layer.spoilage_multiplier(alive), dtype=np.float64)
        else:
            spoil_mult = np.ones(len(alive), dtype=np.float64)
        for pos in range(len(alive)):
            i = int(alive[pos])
            sm = float(spoil_mult[pos])
            for slot in range(INV_SLOTS):
                cid = int(a['inv_cid'][i, slot])
                qty = float(a['inv_qty'][i, slot])
                if cid < 0 or qty <= 0:
                    continue
                rate = rates[cid] ** sm if sm != 1.0 else rates[cid]
                remaining = qty * rate
                if remaining <= 1e-9:
                    remaining = 0.0
                lost = qty - remaining
                a['inv_qty'][i, slot] = remaining
                if remaining == 0:
                    a['inv_cid'][i, slot] = -1
                    a['inv_age'][i, slot] = 0
                else:
                    a['inv_age'][i, slot] += np.float32(1)
                if lost > 0:
                    cell = self._cell(i)
                    self.eco._store(cell, cid, lost)
            if dead[pos]:
                self._die(i, 'starve' if a['energy'][i] <= 0 else 'toxin' if a['health'][i] <= 0 else 'age')
        self.exchange_audit.reconcile(a, rates)

    def _body_spoil_deaths(self, alive, old_death, rates):
        """Batch spoilage; Python visits only occupied lost lots and actual deaths."""
        a = self.a
        cids, qty = a['inv_cid'][alive], a['inv_qty'][alive].astype(np.float64)
        valid = (cids >= 0) & (qty > 0)
        remaining = np.where(valid, qty * rates[np.maximum(cids, 0)], 0)
        remaining = np.where(remaining <= 1e-9, 0, remaining)
        # Account actual rounded stores, rather than ideal pre-rounding loss.
        a['inv_qty'][alive] = remaining
        lost = qty - a['inv_qty'][alive].astype(np.float64)
        a['inv_age'][alive] = np.where(remaining > 0, a['inv_age'][alive] + 1, 0)
        a['inv_cid'][alive] = np.where(remaining > 0, cids, -1)
        cells = a['y'][alive].astype(int) * self.cfg.width + a['x'][alive]
        for c in np.unique(cids[valid]):
            amounts = np.where(cids == c, lost, 0).sum(axis=1)
            by_cell = np.bincount(cells, weights=amounts, minlength=self.eco.n_cells)
            for cell in np.flatnonzero(by_cell > 0):
                self.eco._store(int(cell), int(c), float(by_cell[cell]))
        ref, b = a['body_birth'][alive], a['body'][alive]
        exhausted = ((ref > 0) & (b == 0)).any(axis=1)
        dead = exhausted | (a['energy'][alive] <= 0) | (a['health'][alive] <= 0) | old_death
        for pos in np.flatnonzero(dead):
            i = int(alive[pos])
            if exhausted[pos]:
                e = int(np.flatnonzero((ref[pos] > 0) & (b[pos] == 0))[0])
                cause = 'deficiency:' + self.chem.element_symbols[e]
            else:
                cause = 'starve' if a['energy'][i] <= 0 else 'toxin' if a['health'][i] <= 0 else 'age'
            self._die(i, cause)
        self.exchange_audit.reconcile(a, rates)

    def _observe(self, i):
        if 'body' in self.a:
            return self._observe_body(int(i))
        a = self.a
        cell = self._cell(i)
        # Attention is spent on the current cell and one sampled visible cell.
        radius = int(self._trait("percept", genetics.trait(a["genome"][i], G_PERCEPT), i))
        dx = int(self.rng.integers(-radius, radius + 1))
        dy = int(self.rng.integers(-(radius - abs(dx)), radius - abs(dx) + 1))
        x, y = int(a["x"][i]) + dx, int(a["y"][i]) + dy
        seen = [cell]
        if 0 <= x < self.cfg.width and 0 <= y < self.cfg.height:
            other = y * self.cfg.width + x
            if other != cell:
                seen.append(other)
        attention = knowledge.need_attention(genetics.gene(a, i, G_MEMCAP),
            a['energy'][i], a['health'][i], K_PLACE, -1, self.cfg.base_metab)
        for c in seen:
            kind = int(np.argmax(self.eco.bio[c]))
            knowledge.mem_write(a, i, K_PLACE, c, (-1 - kind, float(self.eco.bio[c, kind]), 0),
                                1, self.tick, attn=attention)
        return cell

    def _observe_batch(self, indices):
        a = self.a
        if 'body' in a:
            if getattr(self, 'body_batch', False):
                from .body_observe import observe_body_batch
                observe_body_batch(self, indices)
                return
            for i in indices:
                self._observe_body(int(i))
            return
        knowledge._observe_places(a['m_kind'], a['m_subj'], a['m_val'], a['m_conf'],
                                  a['m_stamp'], a['m_src'], a['m_hops'], a['genome'],
                                  a['energy'], a['health'], self.cfg.base_metab,
                                  indices, a['x'], a['y'], self.cfg.width, self.cfg.height,
                                  self.eco.bio, self.tick, self.rng)
        # Transient, current-cell senses. No remote stock or NPC cargo is read.
        cells = a['y'][indices].astype(int) * self.cfg.width + a['x'][indices]
        order = np.argsort(indices)
        self._seen_waste = (indices[order].copy(), self.eco.waste_cid[cells[order]].copy(),
                            self.eco.waste_qty[cells[order]].copy())
        self._seen_waste_tick = self.tick

    def _choose(self, idx):
        if 'body' in self.a:
            use_batch = (
                getattr(self, 'body_batch', False)
                and not self.has_sexes()
                and not getattr(self, 'record_decision_trace', False)
            )
            if use_batch:
                from .body_batch import choose_body_batch
                return choose_body_batch(self, idx)
            from .decide_energy import choose_body
            return choose_body(self, idx)
        """Batch one-step utilities with a discounted move/harvest lookahead.

        Hot candidate generation is numpy-only and independent of population
        density. Memory contains observations; no ecology arrays enter here.
        """
        a, n = self.a, len(idx)
        if not n:
            return {}
        started = time.perf_counter()
        genes = a["genome"][idx].astype(np.float32) / 255
        learn_genes = self._trait("learn", genes[:, G_LEARN], idx)
        risk_genes = self._trait("risk", genes[:, G_RISK], idx)
        energy = a["energy"][idx]
        hunger = np.clip((80 * self.cfg.base_metab - energy) / (40 * self.cfg.base_metab), 0, 2)
        ids = a["inv_cid"][idx]
        qty = a["inv_qty"][idx]
        # Predict inventory exergy from L2 and strongest remembered K_PROP.
        safe = np.maximum(ids, 0)
        unique = np.unique(safe)
        feats = np.array([self.chem._features[int(c)] for c in unique])
        features = feats[np.searchsorted(unique, safe)]
        predicted = np.maximum(0, np.einsum("ni,nsi->ns", a["l2_w"][idx, P_ENERGY_YIELD], features)
                               + a["l2_b"][idx, P_ENERGY_YIELD, None])
        kinds, subjects = a["m_kind"][idx], a["m_subj"][idx]
        values = a["m_val"][idx]
        confidence = a["m_conf"][idx] * np.exp(-0.002 * np.maximum(0, self.tick - a["m_stamp"][idx]))
        inventory_confidence = np.zeros(ids.shape)
        yield_memory = (kinds == K_PROP) & (values[:, :, 0] == P_ENERGY_YIELD)
        for slot in range(INV_SLOTS):
            match = yield_memory & (subjects == ids[:, slot, None])
            weights = np.where(match, confidence, -1)
            best = weights.argmax(axis=1)
            rows = np.arange(n)
            conf = weights[rows, best]
            weight = np.maximum(0, conf)
            inventory_confidence[:, slot] = weight
            predicted[:, slot] = ((1 - weight) * predicted[:, slot]
                                  + weight * np.maximum(0, values[rows, best, 1]))
        food_value = predicted * np.minimum(qty, 8) * (ids >= self.cfg.n_elements)
        # One-batch input/catalyst reserves derive only from held recipe beliefs.
        recipe_choices = {}
        for row in np.flatnonzero((kinds == K_RECIPE).any(axis=1)):
            i = int(idx[row])
            cargo = inv.contents(a, i)
            _, reserve, feasible = recipe_options(a, i, self.chem, self.reactions, self.tick, cargo)
            if energy[row] > 35 * self.cfg.base_metab:
                for slot, cid in enumerate(ids[row]):
                    if cid in reserve:
                        food_value[row,slot] = predicted[row,slot] * max(0., min(8., qty[row,slot]-reserve[cid]))
            if feasible:
                recipe_choices[row] = max(feasible, key=lambda item:item[1])
        food_slot = food_value.argmax(axis=1)
        food = food_value[np.arange(n), food_slot]
        # A scarce plant unit can still be worth harvesting when believed
        # yield is high. Quantity alone formerly undervalued rich-seed food.
        plant_feat = self.chem.features(self.food_cid)
        plant_yield = np.maximum(.1, a['l2_w'][idx, P_ENERGY_YIELD] @ plant_feat
                                  + a['l2_b'][idx, P_ENERGY_YIELD])
        match = yield_memory & (subjects == self.food_cid)
        weights = np.where(match, confidence, -1)
        best = weights.argmax(axis=1)
        conf = np.maximum(0, weights[np.arange(n), best])
        plant_yield = (1 - conf) * plant_yield + conf * np.maximum(0, values[np.arange(n), best, 1])
        cells = a["y"][idx].astype(np.int32) * self.cfg.width + a["x"][idx]
        places = (kinds == K_PLACE) & (values[:, :, 0] < 0)
        richness = np.maximum(0, values[:, :, 1]) * confidence
        current = np.max(np.where(places & (subjects == cells[:, None]), richness, 0), axis=1)
        current_slot = np.argmax(np.where(places & (subjects == cells[:, None]), richness, -1), axis=1)
        harvest_kind = np.clip(-1 - values[np.arange(n), current_slot, 0], 0, 1).astype(int)
        # Only remembered places within the perception horizon are candidates.
        px, py = subjects % self.cfg.width, subjects // self.cfg.width
        dist = np.abs(px - a["x"][idx, None]) + np.abs(py - a["y"][idx, None])
        radii = np.floor(self._trait("percept", 1 + 4 * genes[:, G_PERCEPT], idx) + 0.5)
        discount = 0.8 + 0.19 * genes[:, G_TIMEPREF]
        future = np.where(places & (dist > 0) & (dist <= radii[:, None]),
                          richness * discount[:, None] ** np.maximum(1, dist), -1)
        destination = future.argmax(axis=1)
        best_place = subjects[np.arange(n), destination]
        best_rich = np.maximum(0, future[np.arange(n), destination])
        room = np.maximum(0, 4 + 16 * genes[:, G_CARRY] - qty.sum(axis=1))
        u = np.full((n, N_ACTIONS), -30.0)
        u[:, A_REST] = 0.1 + (1 - a["health"][idx])
        u[:, A_STORE] = 0.05 + 0.3 * (1 - genes[:, G_TIMEPREF])
        u[:, A_CONSUME] = np.where(food > 0.01, 2 * hunger * np.minimum(food, 24) - 0.5, -30)
        # Two-step harvest then consume, valued through an energy-yield prior.
        u[:, A_HARVEST] = np.where(room > 0.1, (0.15 + 2 * hunger)
                                  * np.minimum(np.minimum(current, room), 8) * plant_yield * discount - 1, -20)
        # With a food reserve, raw materials have experimental option value.
        u[:, A_HARVEST] = np.maximum(u[:, A_HARVEST], np.where(
            (energy > 75 * self.cfg.base_metab) & (room > 3), 1 + learn_genes, -20))
        recovery = {}
        if getattr(self, '_seen_waste_tick', -1) == self.tick and len(self._seen_waste[0]):
            sensed_indices, sensed_cids, sensed_qty = self._seen_waste
            positions = np.minimum(np.searchsorted(sensed_indices,idx),len(sensed_indices)-1)
            eligible = np.flatnonzero((sensed_indices[positions]==idx) & (energy>65*self.cfg.base_metab)
                & (room>.5) & np.any((sensed_cids[positions]>=self.cfg.n_elements)
                                    & (sensed_qty[positions]>=.1),axis=1))
            if eligible.size:
                cids, amounts = sensed_cids[positions[eligible]], sensed_qty[positions[eligible]].astype(np.float64)
                unique_waste = np.unique(np.maximum(0,cids))
                sizes = np.array([len(self.chem._graphs[int(c)][0]) for c in unique_waste],dtype=np.float64)
                sizes = sizes[np.searchsorted(unique_waste,np.maximum(0,cids))]
                scores = np.minimum(amounts,2.) * (1.+learn_genes[eligible,None].astype(np.float64)*np.sqrt(sizes))
                held = np.sum(np.where(cids[:,:,None]==ids[eligible,None,:],qty[eligible,None,:],0),axis=2)
                scores /= 1.+held/2.
                scores[(cids<self.cfg.n_elements)|(amounts<.1)] = -1.
                best_slots = scores.argmax(axis=1)
                best_values = scores[np.arange(len(eligible)),best_slots]
                for local in np.flatnonzero(best_values>u[eligible,A_HARVEST]):
                    row = int(eligible[local])
                    recovery[row] = int(cids[local,best_slots[local]])
                    u[row,A_HARVEST] = best_values[local]
        # Moving sacrifices a harvest here. Value only the improvement, with
        # two-step discount (move, then harvest/consume), to avoid endless tours
        # of attractive but stale remembered patches.
        improvement = np.maximum(0, np.minimum(best_rich, room) - np.minimum(current, room))
        u[:, A_MOVE] = (1 + 3 * hunger) * improvement * discount**2 - 0.3
        u[:, A_MOVE] += np.where(current < 0.15, 1 + hunger, 0)
        u[:, A_OFFER] = np.where(qty.sum(axis=1) > 0.5, 0.3 + genes[:, G_TRUST] + genes[:, G_SOCIAL], -20)
        u[:, A_ACCEPT] = u[:, A_OFFER] - 0.1
        price_interest = np.max(np.where(kinds == K_PRICE, confidence, 0), axis=1)
        trust = np.max(np.where(kinds == K_TRUST, values[:, :, 0] * confidence, 0), axis=1)
        u[:, A_OFFER] += 0.3 * (price_interest + trust)
        u[:, A_ACCEPT] += 0.3 * (price_interest + trust)
        u[:, A_TELL] = 0.1 + genes[:, G_SOCIAL]
        u[:, A_IMITATE] = 0.1 + learn_genes
        # Paid study has durable value in L2. Its prospective value uses held
        # food, remembered confidence and predicted yield, never property truth.
        u[:, A_INVEST] = np.where((energy > 85 * self.cfg.base_metab) & (food > .1),
            4 * discount * (1 - inventory_confidence[np.arange(n), food_slot])
            * predicted[np.arange(n), food_slot] / (1 + predicted[np.arange(n), food_slot])
            * (1 + learn_genes) - 2, -30)
        # Curiosity loses to urgent needs, but can motivate experiments.
        u[:, A_EXPLORE] = np.where((energy > 50 * self.cfg.base_metab) & (qty.sum(axis=1) >= 2),
                                  0.6 + learn_genes + risk_genes, -20)
        recipe = kinds == K_RECIPE
        u[:, A_REACT] = np.where((qty.sum(axis=1) >= 2) & (energy > 12),
                                0.6 + learn_genes, -20)
        for row, (rid, value) in recipe_choices.items():
            if energy[row] > 55 * self.cfg.base_metab:
                u[row,A_REACT] = 1. + min(5., value)
        danger = np.max(np.where(kinds == K_DANGER, values[:, :, 0] * confidence, 0), axis=1)
        vigilance = genetics.vigilance(a['genome'][idx])
        danger *= 0.5 + vigilance
        u[:, A_MOVE] += danger * (1 - risk_genes)
        u[:, A_STORE] += danger
        episodes = (kinds == K_EPISODE) & (values[:, :, 0] >= 0) & (values[:, :, 0] < N_ACTIONS)
        learned = np.argmax(np.where(episodes, confidence, -1), axis=1)
        rows = np.flatnonzero(episodes.any(axis=1))
        remembered_acts = values[rows, learned[rows], 0].astype(int)
        u[rows, remembered_acts] += 0.4 * learn_genes[rows] * confidence[rows, learned[rows]]
        # One sampled cell-mate, with a noisy silhouette of cargo quantity.
        # No victim property truth/precise cargo or energy enters valuation.
        # Every temperament can consider force; aggression changes preferences,
        # rather than preventing generation of an otherwise profitable option.
        victims = np.full(n, -1, dtype=np.int32)
        loot_reports = np.zeros(n)
        present = np.flatnonzero(a['alive'])
        locations = a['y'][present].astype(np.int32) * self.cfg.width + a['x'][present]
        order = np.argsort(locations, kind='stable')
        members = present[order]
        counts = np.bincount(locations, minlength=self.eco.n_cells)
        offsets = np.r_[0, np.cumsum(counts)]
        ranks = np.empty(len(a['alive']), dtype=int)
        ranks[members] = np.arange(len(members))
        available = counts[cells] - 1
        rows = np.flatnonzero(available > 0)
        if rows.size:
            picks = offsets[cells[rows]] + (self.rng.random(len(rows)) * available[rows]).astype(int)
            picks += picks >= ranks[idx[rows]]
            jj = members[picks]
            victims[rows] = jj
            # A sampled local attack stance is a public cue, not hidden intent.
            threat = vigilance[rows] * (a['last_action'][jj] == A_SEIZE)
            u[rows, A_STORE] += 2 * threat
            u[rows, A_MOVE] += threat * (1 - risk_genes[rows])
            # Four-unit visual bins plus lognormal noise are observations,
            # not a read of hidden compound identities or their true worth.
            silhouette = 4 * np.ceil(a['inv_qty'][jj].sum(axis=1) / 4)
            visibility_sd = .55 - .2 * vigilance[rows]
            silhouette *= self.rng.lognormal(-.5 * visibility_sd**2, visibility_sd, len(rows))
            # Empty-handed agents still have L2 priors about a possible meal.
            own_value = np.maximum(0.5, np.max(predicted[rows], axis=1))
            estimated_value = silhouette * own_value
            loot_reports[rows] = estimated_value
            strength = self._trait("strength", 0.5 + 1.5 * genes[rows, G_STRENGTH], idx[rows])
            rough_guard = 1.3 * (0.5 + 1.5 * np.round(a['genome'][jj, G_STRENGTH] / 255 * 4) / 4
                                  + .25 * (a['last_action'][jj] == A_STORE))
            # Estimate own gear from L2, which can itself be mistaken.
            power_est = np.maximum(0, np.einsum('ni,nsi->ns',
                a['l2_w'][idx[rows], P_POWER], features[rows]) + a['l2_b'][idx[rows], P_POWER, None])
            power = strength * (1 + np.max(power_est * (qty[rows] > 0), axis=1))
            probability = 1 / (1 + np.exp((rough_guard - power) / np.maximum(.5, .5 * (rough_guard + power))))
            loot = np.minimum(room[rows], .4 * silhouette) * own_value
            injury_cost = (1 - probability) * (2 + 4 * (1 - risk_genes[rows]))
            injury_cost += .008 * energy[rows]  # expected loss of own free store on fatal combat
            gain = 2 * (.3 + hunger[rows]) * probability * loot * discount[rows] - .7 - injury_cost
            gain -= (1 - a['health'][idx[rows]]) * 8 + danger[rows] + threat
            u[rows, A_SEIZE] = np.where(room[rows] > .1, gain + genes[rows, G_AGGR], -30)
        # Gumbel-max samples softmax without exponentiating large hunger values.
        noise = self.rng.gumbel(size=u.shape) * (0.35 + 0.4 * risk_genes[:, None])
        acts = np.argmax(u + noise, axis=1)
        actions = {}
        for row, i in enumerate(idx):
            act = int(acts[row])
            d = dict(act=act)
            if act == A_MOVE:
                target = int(best_place[row])
                dx = int(np.sign(target % self.cfg.width - int(a["x"][i])))
                dy = int(np.sign(target // self.cfg.width - int(a["y"][i])))
                if best_rich[row] <= current[row] or not (dx or dy):
                    dx, dy = ((1, 0), (-1, 0), (0, 1), (0, -1))[int(self.rng.integers(4))]
                elif dx and dy:
                    dy = 0
                d["dir"] = (dx, dy)
            elif act == A_CONSUME:
                d.update(cid=int(ids[row, food_slot[row]]), qty=min(8., float(food_value[row,food_slot[row]])
                    / max(1e-9,float(predicted[row,food_slot[row]]))))
            elif act == A_REACT and row in recipe_choices:
                d['reaction'] = recipe_choices[row][0]
            elif act == A_INVEST:
                d['cid'] = int(ids[row, food_slot[row]])
            elif act == A_HARVEST:
                if row in recovery:
                    d.update(target=('waste', recovery[row]), qty=2.)
                    actions[int(i)] = d
                    continue
                # Opportunistic mineral collection when believed plants are scarce.
                d["target"] = (("elem", int(self.rng.integers(self.cfg.n_elements)))
                               if hunger[row] < 0.2 and self.rng.random() < 0.6 else ("bio", int(harvest_kind[row])))
                if d["target"][0] == "bio":
                    # Leave some reproducing biomass: a discounted second
                    # harvest has value, whereas an emptied patch cannot regrow.
                    estimate = max(0.0, float(values[row, current_slot[row], 1]))
                    d["qty"] = max(0.01, min(8, estimate * 0.9))
            elif act == A_SEIZE and victims[row] >= 0:
                d["target_id"] = int(a["id"][victims[row]])
                knowledge.mem_write(a, int(i), K_PRICE, d['target_id'], (loot_reports[row], 0, 0),
                                    .55, self.tick, src=int(a['id'][i]))
            actions[int(i)] = d
        self.decisions_total += n
        self.decision_seconds += time.perf_counter() - started
        return actions

    def _reaction(self, i, action):
        if 'body' in self.a:
            # B1 has one intake evaluator/recipe namespace. Manual REACT and
            # EXPLORE must not write legacy recipe ids into that memory cache.
            selected = action.get('reaction')
            recipes = getattr(self, 'body_recipes', [])
            if isinstance(selected, (int, np.integer)) and 0 <= selected < len(recipes):
                return self._consume_body(i, dict(cid=recipes[selected]['cid'],body_recipe=int(selected),qty=8))
            if action['act'] == A_EXPLORE:
                cargo = inv.contents(self.a, i)
                if cargo:
                    return self._consume_body(i, dict(cid=min(cargo),qty=min(8,cargo[min(cargo)])))
            return
        if getattr(self, "thermodynamics", "legacy") == "formation":
            return self._reaction_formation(i, action)
        a = self.a
        cargo = inv.contents(a, i)
        if not cargo:
            return
        explore = action["act"] == A_EXPLORE
        selected = action.get("reaction")
        if selected is not None:
            if not isinstance(selected, (int, np.integer)) or not 0 <= selected < len(self.reactions):
                return
            rxn = self.reactions[selected]
        else:
            candidates = self.chem.candidate_reactions(sorted(cargo), self.rng)
            candidates = [r for r in candidates if all(cargo.get(c, 0) > .05 for c in r.consumes)]
            # Structural features and L2 predictions are available; reaction
            # truth/dG is not available to the planning agent. Exploration has
            # a structural joining bonus, paid for with actual energy below.
            goods = sorted({c for r in candidates for side in (r.consumes, r.produces) for c in side})
            features = np.array([self.chem._features[c] for c in goods])
            predicted = (np.maximum(0, features @ a['l2_w'][i, P_ENERGY_YIELD] + a['l2_b'][i, P_ENERGY_YIELD])
                         if goods else np.empty(0))
            estimates = dict(zip(goods, predicted.tolist()))
            def utility(r):
                def estimate(side):
                    return sum(estimates[c] * q for c, q in side.items())
                complexity = max(len(self.chem._graphs[c][0]) for c in r.produces)
                return estimate(r.produces) - estimate(r.consumes) + (1.0 if explore else 0.4) * complexity
            rxn = max(candidates, key=lambda r: utility(r) + self.rng.gumbel() * .5, default=None)
        if rxn is None:
            return
        if explore:
            self._pay(i, 0.5 * self.cfg.base_metab)
            self._learn_prop(i, next(iter(cargo)))
        extent = min(1.0, min(cargo.get(c, 0) / q for c, q in rxn.consumes.items()))
        if extent <= .05:
            return
        delta = (self._chemical_energy_local(rxn.produces)
                 - self._chemical_energy_local(rxn.consumes)) * extent
        # Cover product exergy as well as the module's activation requirement.
        # This adapter prevents its formation-sign convention creating free fuel.
        # Replaying uses a previously observed catalyst. An experiment tries a
        # spare carried good without consulting the hidden compatibility list.
        spare = [c for c in sorted(cargo) if c not in rxn.consumes and cargo[c] >= .05]
        catalyst = (next((c for c in spare if c in rxn.catalysts), None) if selected is not None
                    else (spare[int(self.rng.integers(len(spare)))] if spare else None))
        catalyzed = catalyst is not None and catalyst in rxn.catalysts
        barrier = rxn.barrier * (.5 if catalyzed else 1.)
        energy = max(barrier * extent, rxn.dG * extent, delta, 0) + (0.5 if explore else 0)
        # Chemical work can be powered directly by a separate carried fuel.
        # It does not pass through food assimilation or create free energy.
        free = float(a['energy'][i])
        draw = min(energy, max(0., free - 45*self.cfg.base_metab))
        needed = energy-draw
        fuels = []
        if needed > 1e-9:
            _, reserved, _ = recipe_options(a,i,self.chem,self.reactions,self.tick,cargo)
            for c in sorted(cargo, key=lambda c: believed_yield(a,i,c,self.chem,self.tick)):
                if c in rxn.consumes or c == catalyst:
                    continue
                q = max(0., cargo[c]-reserved.get(c,0.))
                work = .65*self.chem.exergy_value(c)
                if work > 0 and needed > 1e-9:
                    use = min(q, needed/work)
                    if use > 0:
                        fuels.append((c,use,work))
                        needed -= use*work
        if needed > 1e-6:
            # No partial fuel destruction on a failed payment.
            fuels = []
            draw = energy
        if free < draw:
            return
        result = self.chem.react({c: q / extent for c, q in cargo.items()}, rxn, energy / extent, catalyst=catalyst)
        if not result.ok:
            return
        observed = Reaction(dict(rxn.consumes), dict(rxn.produces), rxn.dG, rxn.barrier,
                            (catalyst,) if catalyzed else ())
        # Catalog access alone never grants recipe knowledge. Only a successful
        # measured rewrite is recorded, including only demonstrated catalysis.
        if not hasattr(self, '_recipe_index'):
            self._recipe_index = {}
        key = (tuple(sorted(observed.consumes.items())), tuple(sorted(observed.produces.items())), observed.catalysts)
        rid = self._recipe_index.get(key)
        if rid is None:
            self.reactions.append(observed)
            rid = len(self.reactions)-1
            self._recipe_index[key] = rid
        # Only consumption charges the free store. Reaction release is heat;
        # all useful reaction products remain material in inventory/ecology.
        before = float(a["energy"][i])
        a["energy"][i] = max(0, free-draw)
        work_paid = 0.
        for cid, quantity, work in fuels:
            removed = inv.remove(a,i,cid,quantity)
            self.exchange_audit.discard(int(a['id'][i]),cid,removed)
            delivered = removed*work
            work_paid += delivered
            self.energy_heat += self.chem.exergy_value(cid)*removed-delivered
            for elem,count in zip(*np.unique(self.chem.graph(cid)[0],return_counts=True)):
                self._emit(self._cell(i),int(elem),removed*int(count))
            if not hasattr(self,'_work_by_good'):
                self._work_by_good = {}
            self._work_by_good[cid] = self._work_by_good.get(cid,0.)+removed
        for cid, qty in result.consumed.items():
            removed = inv.remove(a, i, cid, qty * extent)
            self.exchange_audit.discard(int(a['id'][i]), cid, removed)
        for cid, qty in result.produced.items():
            self._put(i, cid, qty * extent)
            self._learn_prop(i, cid)
        noisy_dg = rxn.dG + self.rng.normal(0, .15 * max(1, abs(rxn.dG)))
        observed_cost = energy / extent * self.rng.lognormal(-.005, .1)
        knowledge.mem_write(a, i, K_RECIPE, next(iter(rxn.produces)), (rid, noisy_dg, observed_cost),
                            .65, self.tick)
        # The module's formation/exergy signs differ. Account the actual
        # exergy change rather than double-crediting result.released.
        rxn_heat = before - float(a["energy"][i]) + work_paid - delta
        self.energy_heat += rxn_heat
        self.heat_sink(np.array([self._cell(i)], dtype=np.int64), np.array([rxn_heat], dtype=np.float64))
        self._event("explore" if explore else "react", i, dict(reaction=rid,
            catalyst=catalyst if catalyzed else None, catalyst_tried=catalyst, extent=extent))

    def _chemical_energy_local(self, contents):
        return sum(self.chem.exergy_value(c) * q for c, q in contents.items())

    def _reaction_formation(self, i, action):
        """Single energy path: debit work once, released to agent, heat to U/export."""
        import numpy as np
        from .energy import required_work
        a = self.a
        cargo = inv.contents(a, i)
        if not cargo:
            return
        explore = action["act"] == A_EXPLORE
        selected = action.get("reaction")
        if selected is not None:
            if not isinstance(selected, (int, np.integer)) or not 0 <= selected < len(self.reactions):
                return
            rxn = self.reactions[selected]
        else:
            candidates = self.chem.candidate_reactions(sorted(cargo), self.rng)
            candidates = [r for r in candidates if all(cargo.get(c, 0) > .05 for c in r.consumes)]
            goods = sorted({c for r in candidates for side in (r.consumes, r.produces) for c in side})
            features = np.array([self.chem._features[c] for c in goods]) if goods else np.empty((0, 8))
            predicted = (np.maximum(0, features @ a['l2_w'][i, P_ENERGY_YIELD] + a['l2_b'][i, P_ENERGY_YIELD])
                         if goods else np.empty(0))
            estimates = dict(zip(goods, predicted.tolist()))
            def utility(r):
                def estimate(side):
                    return sum(estimates[c] * q for c, q in side.items())
                complexity = max(len(self.chem._graphs[c][0]) for c in r.produces)
                return estimate(r.produces) - estimate(r.consumes) + (1.0 if explore else 0.4) * complexity
            rxn = max(candidates, key=lambda r: utility(r) + self.rng.gumbel() * .5, default=None)
        if rxn is None:
            return
        extent = min(1.0, min(cargo.get(c, 0) / q for c, q in rxn.consumes.items()))
        if extent <= .05:
            return
        spare = [c for c in sorted(cargo) if c not in rxn.consumes and cargo[c] >= .05]
        catalyst = (next((c for c in spare if c in rxn.catalysts), None) if selected is not None
                    else (spare[int(self.rng.integers(len(spare)))] if spare else None))
        catalyzed = catalyst is not None and catalyst in rxn.catalysts
        barrier = rxn.barrier * (.5 if catalyzed else 1.)
        dH = (sum(float(self.chem.formation_energy(c)) * q for c, q in rxn.produces.items())
              - sum(float(self.chem.formation_energy(c)) * q for c, q in rxn.consumes.items()))
        energy = required_work(dH, barrier) * extent + (0.5 if explore else 0)
        # catalysis uses existing half-barrier law only with physically present material
        if catalyzed and (catalyst is None or cargo.get(catalyst, 0) < .05):
            catalyzed = False
            catalyst = None
            barrier = rxn.barrier
            energy = required_work(dH, barrier) * extent + (0.5 if explore else 0)
        free = float(a['energy'][i])
        if free < energy - 1e-9:
            return
        if explore:
            # exploration surcharge included in energy above; learn first
            self._learn_prop(i, next(iter(cargo)))
        unit_need = required_work(dH, barrier)
        result = self.chem.react({c: q / extent for c, q in cargo.items()}, rxn, unit_need + (0.5 / extent if explore else 0.0),
                                 catalyst=catalyst if catalyzed else None)
        if not result.ok:
            # Failed attempt dissipates the paid work as heat (no free refund).
            pool0 = self._pool_layer()
            if pool0 is not None:
                try:
                    pool0.U[int(self._cell(i))] += energy
                    pool0._sync_T_from_U()
                except Exception:
                    self.energy_heat += energy
            else:
                self.energy_heat += energy
            a["energy"][i] = np.float32(max(0.0, free - energy))
            return
        observed = Reaction(dict(rxn.consumes), dict(rxn.produces), rxn.dG, rxn.barrier,
                            (catalyst,) if catalyzed else ())
        if not hasattr(self, '_recipe_index'):
            self._recipe_index = {}
        key = (tuple(sorted(observed.consumes.items())), tuple(sorted(observed.produces.items())), observed.catalysts)
        rid = self._recipe_index.get(key)
        if rid is None:
            self.reactions.append(observed)
            rid = len(self.reactions)-1
            self._recipe_index[key] = rid
        # single debit of work
        before = free
        a["energy"][i] = np.float32(max(0.0, free - energy))
        for cid, qty in result.consumed.items():
            removed = inv.remove(a, i, cid, qty * extent)
            self.exchange_audit.discard(int(a['id'][i]), cid, removed)
        for cid, qty in result.produced.items():
            self._put(i, cid, qty * extent)
            self._learn_prop(i, cid)
        released = float(result.released) * extent
        heat = float(result.heat) * extent
        # released returns as free agent energy; heat into U or export
        a["energy"][i] = np.float32(float(a["energy"][i]) + released)
        pool = self._pool_layer()
        if pool is not None:
            try:
                pool.U[int(self._cell(i))] += heat
                pool._sync_T_from_U()
            except Exception:
                self.energy_heat += heat
        else:
            self.energy_heat += heat
        noisy_dg = rxn.dG + self.rng.normal(0, .15 * max(1, abs(rxn.dG)))
        observed_cost = energy / extent * self.rng.lognormal(-.005, .1) if extent else energy
        knowledge.mem_write(a, i, K_RECIPE, next(iter(rxn.produces)), (rid, noisy_dg, observed_cost),
                            .65, self.tick)
        self._event("explore" if explore else "react", i, dict(reaction=rid,
            catalyst=catalyst if catalyzed else None, catalyst_tried=catalyst, extent=extent))

    def _learn_prop(self, i, cid):
        if 'body' in self.a:
            self._body_census(i, cid)
            return
        props = self._properties.properties(cid)
        feat = self.chem._features[int(cid)]
        # A food trial estimates yield and one other property. Attention limits
        # precision; even full attention has sensor error. Never train L2 on
        # the unobserved truth vector (the former oracle leak).
        a = self.a
        _learn_property_kernel(int(i), int(cid), props, feat, a['genome'], a['l2_w'], a['l2_b'],
            a['m_kind'], a['m_subj'], a['m_val'], a['m_conf'], a['m_stamp'], a['m_src'],
            a['m_hops'], a['id'], self.tick, self.rng,
            a['energy'], a['health'], self.cfg.base_metab)

    def _invest(self, i, action):
        """Spend free energy on repeated study of a personally held good.

        Only noisy sampled observations train the existing durable L2 model.
        Matter stays in inventory; the entire study cost is ledgered as heat.
        """
        cid = action.get('cid', self.food_cid)
        cost = 2 * self.cfg.base_metab
        if (not isinstance(cid, (int, np.integer)) or not 0 <= cid < self.chem.n_compounds
                or inv.total_qty(self.a, i, cid) <= 0 or self.a['energy'][i] < cost):
            return
        self._pay(i, cost)
        for _ in range(2):
            self._learn_prop(i, int(cid))
        self._event('invest', i, dict(cid=int(cid), energy_cost=cost))

    def _learn_props(self, pairs):
        """Batch independent harvest sensors without changing observations."""
        if 'body' in self.a:
            for i, cid in pairs:
                self._body_census(int(i), int(cid))
            return
        if not pairs:
            return
        pairs = np.asarray(pairs, dtype=np.int64)
        unique, lookup = np.unique(pairs[:, 1], return_inverse=True)
        props = np.array([self._properties.properties(int(c)) for c in unique])
        feats = np.array([self.chem._features[int(c)] for c in unique])
        a = self.a
        _learn_properties_kernel(pairs, lookup, props, feats, a['genome'],
            a['l2_w'], a['l2_b'], a['m_kind'], a['m_subj'], a['m_val'],
            a['m_conf'], a['m_stamp'], a['m_src'], a['m_hops'], a['id'],
            self.tick, self.rng, a['energy'], a['health'], self.cfg.base_metab)

    def _consume(self, i, d, *, learn=True):
        if getattr(self, "thermodynamics", "legacy") == "formation":
            return self._consume_formation(i, d, learn=learn)
        cid = d.get("cid", self.food_cid)
        qty = float(d.get("qty", 8))
        if (not isinstance(cid, (int, np.integer)) or not 0 <= cid < self.chem.n_compounds
                or not np.isfinite(qty) or qty <= 0):
            return
        q = inv.remove(self.a, i, cid, qty)
        if q <= 0:
            return
        self.exchange_audit.discard(int(self.a['id'][i]), cid, q)
        if not hasattr(self, '_consumed_by_good'):
            self._consumed_by_good = {}
        self._consumed_by_good[cid] = self._consumed_by_good.get(cid, 0.) + q
        available = self.chem.exergy_value(cid) * q
        # Saturation caps assimilation at unity; the rest is waste heat.
        efficiency = min(0.95, 0.8 * self._trait("assim", genetics.trait(self.a["genome"][i], G_ASSIM), i))
        before = float(self.a["energy"][i])
        self.a["energy"][i] += available * efficiency
        gain = float(self.a["energy"][i]) - before
        self.energy_heat += available - gain
        if not hasattr(self, '_consumed_atoms'):
            self._consumed_atoms = {}
        if cid not in self._consumed_atoms:
            self._consumed_atoms[cid] = list(zip(*np.unique(self.chem.graph(cid)[0], return_counts=True)))
        for elem, count in self._consumed_atoms[cid]:
            self._emit(self._cell(i), int(elem), q * int(count))
            self.a["sat"][i, elem] += q * count
        if learn:
            self._learn_prop(i, cid)
        return int(cid)

    def _consume_formation(self, i, d, *, learn=True):
        """Best downhill contact route with paid activation; assimilation on released."""
        if 'body' in self.a:
            return self._consume_body(i, d)
        import numpy as np
        from .energy import required_work
        cid = d.get("cid", self.food_cid)
        qty = float(d.get("qty", 8))
        if (not isinstance(cid, (int, np.integer)) or not 0 <= cid < self.chem.n_compounds
                or not np.isfinite(qty) or qty <= 0):
            return
        cid = int(cid)
        have = float(inv.total_qty(self.a, i, cid))
        if have <= 0:
            return
        ox = getattr(self.chem, "ox_cid", None)
        try:
            routes = self.chem.contact_routes(cid, ox)
        except Exception:
            routes = []
        downhill = []
        for rxn in routes:
            n = int(rxn.consumes.get(cid, 0))
            if n <= 0:
                continue
            dH = (sum(float(self.chem.formation_energy(c)) * q for c, q in rxn.produces.items())
                  - sum(float(self.chem.formation_energy(c)) * q for c, q in rxn.consumes.items()))
            if dH >= 0:
                continue
            downhill.append((dH / n, dH, rxn, n))
        if not downhill:
            return
        # greatest total chemical drop per requested molecule, canonical tie-break
        downhill.sort(key=lambda t: (t[0], tuple(sorted(t[2].consumes.items())),
                                      tuple(sorted(t[2].produces.items()))))
        _, dH_unit, rxn, n = downhill[0]
        extent_mol = min(qty, have) / n
        # Paid activation from agent free energy. Activation is per elementary event: the agent
        # must fund the first one; each later event is funded by the energy the previous events
        # released (sequential processing within the tick). If one event's assimilated release
        # does not cover the next event's activation, the extent is what free energy alone pays.
        unit_work = required_work(dH_unit, float(rxn.barrier))
        free = float(self.a["energy"][i])
        if free < unit_work - 1e-9:
            return
        efficiency = min(0.95, 0.8 * self._trait("assim", genetics.trait(self.a["genome"][i], G_ASSIM), i))
        # Chem.react, exothermic branch: the paid barrier leaves as heat, 0.7*(-dH) is released per event.
        if unit_work > 0 and efficiency * 0.7 * (-dH_unit) < unit_work:
            extent_mol = min(extent_mol, free / unit_work)
        pool = self._pool_layer()
        co_atoms = {}
        if pool is None:
            # No atmosphere layer: co-reactants are assembled from this cell's element stock
            # (mass conserved); missing atoms limit the extent, none are created.
            cell = self._cell(i)
            for c, q in rxn.consumes.items():
                if int(c) == cid:
                    continue
                atoms = np.bincount(self.chem.graph(int(c))[0], minlength=self.cfg.n_elements).astype(np.float64) * float(q)
                co_atoms[int(c)] = atoms
                need_e = atoms > 0
                if need_e.any():
                    extent_mol = min(extent_mol, float(np.min(self.eco.stock[cell][need_e] / atoms[need_e])))
            if extent_mol <= 1e-12:
                return
        need = unit_work * extent_mol
        before = free
        # May dip below zero only inside this transaction: the release added below repays it.
        self.a["energy"][i] = np.float32(free - need)
        # remove reactants (carried cid; ox from atmosphere)
        removed = inv.remove(self.a, i, cid, n * extent_mol)
        if removed <= 0:
            self.a["energy"][i] = np.float32(before)
            return
        self.exchange_audit.discard(int(self.a['id'][i]), cid, removed)
        extent = removed / n
        # Activation is paid for the events that actually happen (removed may round below the plan).
        self.a["energy"][i] = np.float32(before - unit_work * extent)
        reactants = {}
        for c, q in rxn.consumes.items():
            if int(c) == cid:
                reactants[c] = removed / extent
            else:
                reactants[c] = float(q)
        res = self.chem.react(reactants, rxn, required_work(dH_unit, float(rxn.barrier)))
        if not res.ok:
            self._put(i, cid, removed)
            self.a["energy"][i] = np.float32(before)
            return
        efficiency = min(0.95, 0.8 * self._trait("assim", genetics.trait(self.a["genome"][i], G_ASSIM), i))
        released = float(res.released) * extent
        heat = float(res.heat) * extent
        gain = released * float(efficiency)
        self.a["energy"][i] = np.float32(float(self.a["energy"][i]) + gain)
        rest = (released - gain) + heat
        # consumed co-reactants from the atmosphere (ox): debit pool balances
        for c, atoms in co_atoms.items():
            # Element stock is the H=0 reference: assembling the co-reactant from it released
            # -H(c) beyond what react() accounted for; it leaves as heat.
            self.eco.stock[self._cell(i)] -= (atoms * extent).astype(self.eco.stock.dtype)
            self.energy_heat += -float(self.chem.formation_energy(int(c))) * float(rxn.consumes[c]) * extent
        for c, q in rxn.consumes.items():
            if int(c) == cid:
                continue
            amt = float(q) * extent
            if pool is not None:
                try:
                    pool._atm_atoms = pool._atm_atoms - np.asarray(
                        np.bincount(self.chem.graph(int(c))[0],
                                    minlength=self.cfg.n_elements),
                        dtype=np.float64) * amt
                    pool._atm_H -= float(self.chem.formation_energy(int(c))) * amt
                except Exception:
                    pass
        if pool is not None:
            try:
                cell = self._cell(i)
                pool.U[int(cell)] += rest
                pool._sync_T_from_U()
            except Exception:
                self.energy_heat += rest
        else:
            self.energy_heat += rest
        if not hasattr(self, '_consumed_by_good'):
            self._consumed_by_good = {}
        self._consumed_by_good[cid] = self._consumed_by_good.get(cid, 0.) + removed
        # products: atoms emitted, compounds stored
        for c, q in res.produced.items():
            amt = float(q) * extent
            if int(c) < self.cfg.n_elements:
                self._emit(self._cell(i), int(c), amt)
                self.a["sat"][i, int(c)] += amt
            else:
                self._put(i, int(c), amt)
        # consumed co-reactant atoms accounting (satiety for carried part only)
        if cid not in getattr(self, '_consumed_atoms', {}):
            if not hasattr(self, '_consumed_atoms'):
                self._consumed_atoms = {}
            self._consumed_atoms[cid] = list(zip(*np.unique(self.chem.graph(cid)[0], return_counts=True)))
        for elem, count in self._consumed_atoms[cid]:
            self.a["sat"][i, elem] += removed * int(count) / max(1, 1)
        if learn:
            self._learn_prop(i, cid)
        return int(cid)

    def _die(self, i, cause):
        a = self.a
        if 'body' in a and not a['alive'][i] and not np.any(a['body'][i]):
            return
        if 'body' in a:
            cell = self._cell(i)
            self.eco.stock[cell] = self.eco.stock[cell].astype(np.float64) + a['body'][i, :self.cfg.n_elements]
            for field in BODY_FIELDS:
                a[field][i] = -1 if field in ('body_m_cid', 'body_m_recipe') else 0
            self.body_phi[i], self.body_limiting[i] = 0, -1
        self.exchange_audit.death(int(a['id'][i]))
        if a["is_player"][i]:
            self._player_dead = (int(a["id"][i]), int(a["x"][i]), int(a["y"][i]),
                                 genetics.trait(a["genome"][i], G_PERCEPT))
        for cid, qty in inv.contents(a, i).items():
            self._emit(self._cell(i), cid, qty)
        a["inv_cid"][i] = -1
        a["inv_qty"][i] = a["inv_age"][i] = 0
        self._pay(i, float(a["energy"][i]))
        a["health"][i] = 0
        a["alive"][i] = False
        self._offers.pop(int(i), None)
        self.deaths += 1
        self._window_deaths += 1
        if cause == "violence":
            self.violent_deaths += 1
            self._window_violent += 1
        for layer in getattr(self, "layers", []):
            layer.on_death(np.array([i], dtype=np.int64))
        self._event("death", i, dict(cause=cause), cause=cause)

    def kill(self, idx, cause="unspecified"):
        """Perform existing death handling including inventory drop for agent(s) idx."""
        if isinstance(idx, (int, np.integer)):
            targets = [int(idx)]
        else:
            targets = [int(x) for x in idx]
        for i in targets:
            if 0 <= i < len(self.a["alive"]) and self.a["alive"][i]:
                self._die(i, cause)

    def knowledge_inheritance_fraction(self) -> float:
        """Fraction of knowledge inherited upon reproduction (layer override or built-in 0.3)."""
        for layer in getattr(self, "layers", []):
            val = layer.knowledge_inheritance_fraction()
            if val is not None:
                return float(val)
        return float(genetics.KNOWLEDGE_FRACTION)

    def heat_sink(self, cell_array, q_array):
        """Dispatch heat released per cell to layers."""
        cells = np.atleast_1d(np.asarray(cell_array, dtype=np.int64))
        q = np.atleast_1d(np.asarray(q_array, dtype=np.float64))
        for layer in getattr(self, "layers", []):
            layer.heat_sink(cells, q)

    def cell_temperature(self, cells):
        """float array of temperatures for given cell indices, or None if no layer models it."""
        cells_arr = np.atleast_1d(np.asarray(cells, dtype=np.int64))
        if getattr(self, "climate_state", None) is not None:
            return np.asarray(self.climate_state.T_air_K[cells_arr] / 288.15, dtype=np.float32)
        for layer in getattr(self, "layers", []):
            t = layer.cell_temperature(cells_arr)
            if t is not None:
                return np.asarray(t, dtype=np.float32)
        return None

    def _climate_mass_and_elements(self):
        """Return (mass, elem_counts) of the atmospheric gas column in parcel units."""
        st = getattr(self, "climate_state", None)
        n_e = int(self.cfg.n_elements)
        if st is None:
            return 0.0, np.zeros(n_e, dtype=np.float64)
        pm = float(getattr(self.eco, "parcel_moles", 0.0) or 0.0)
        if pm <= 0.0:
            if getattr(self.eco, "physical_units", False):
                from .world_geo import parcel_moles
                pm = float(parcel_moles())
            else:
                pm = 1.0
        syms = getattr(self.chem, "element_symbols", None)
        elem_mass = np.asarray(self.chem.elem_mass, dtype=np.float64)
        species_sums = st.gas_mol.sum(axis=0, dtype=np.float64) / pm
        elems = np.zeros(n_e, dtype=np.float64)
        mass = 0.0
        from .world_geo import _parse_formula
        for k, name in enumerate(st.species):
            q = float(species_sums[k])
            if q == 0.0:
                continue
            counts = _parse_formula(name)
            if syms and counts and all(s in syms for s in counts):
                vec = np.zeros(n_e, dtype=np.float64)
                for s, cnt in counts.items():
                    vec[syms.index(s)] += float(cnt)
                elems += q * vec
                mass += q * float(vec @ elem_mass)
            else:
                mm_kg = float(getattr(st, "molar_mass", {}).get(name, 0.0289647))
                mass += q * (mm_kg * 1000.0)
        return float(mass), elems

    def _init_climate(self):
        """Initialise ClimateState from the world's planet and register its mass/elements."""
        if getattr(self, "climate_state", None) is not None:
            return
        from . import climate
        geo = next(
            (l for l in getattr(self, "layers", ()) if hasattr(l, "terrain") and hasattr(l, "planet")),
            None,
        )
        planet = getattr(geo, "planet", None) if geo is not None else None
        terrain = getattr(geo, "terrain", None) if geo is not None else None
        water = terrain.get("water") if isinstance(terrain, dict) else None
        if planet is None:
            from .terrain import generate_planet, planet_for
            t = generate_planet(self.cfg.width, self.cfg.height, self.cfg.n_elements, rng=self.cfg.seed + 1000)
            planet = planet_for(
                self.cfg.seed + 1000,
                self.cfg.width,
                self.cfg.height,
                t["elevation"],
                t["water"],
                t["river"],
                t["coast"],
            )
            if water is None:
                water = t["water"]
        cell_edge_m = float(getattr(self.eco, "cell_edge_m", 0.0) or 0.0) or None
        self.climate_state = climate.from_planet(
            planet,
            width=self.cfg.width,
            height=self.cfg.height,
            cell_edge_m=cell_edge_m,
            water=water,
            seed=int(self.cfg.seed),
        )
        gas_mass, gas_elems = self._climate_mass_and_elements()
        self._mass_initial = float(getattr(self, "_mass_initial", 0.0)) + gas_mass
        if hasattr(self, "_body_initial_elements"):
            self._body_initial_elements = self._body_initial_elements + gas_elems

    def _step_climate(self):
        """Advance climate one tick after ecology, sync T_air_K, and emit events."""
        st = getattr(self, "climate_state", None)
        if st is None:
            return
        from . import climate, planet_gen
        geo = next(
            (l for l in getattr(self, "layers", ()) if hasattr(l, "terrain") and hasattr(l, "planet")),
            None,
        )
        terrain = getattr(geo, "terrain", None) if geo is not None else None
        insol_factor = terrain["insol"].ravel() if (isinstance(terrain, dict) and "insol" in terrain) else None

        fuel_cid = int(self.food_cid)
        slot = None
        for idx_s, c_val in enumerate(getattr(self.eco, "bio_cids", ())):
            if int(c_val) == fuel_cid:
                slot = idx_s
                break
        pm = float(getattr(self.eco, "parcel_moles", 0.0) or 0.0)
        if pm <= 0.0:
            if getattr(self.eco, "physical_units", False):
                from .world_geo import parcel_moles
                pm = float(parcel_moles())
            else:
                pm = 1.0
        fuel_mol = self.eco.bio[:, slot].astype(np.float64) * pm if slot is not None else None

        prev_burning = getattr(st, "_burning_prev", np.zeros(st.n_cells, dtype=np.float64)) > 0.0
        tpd = max(1, int(getattr(self.cfg, "ticks_per_day", 24)))
        dt_s = 86400.0 / float(tpd) if tpd != 24 else None
        cell_edge_m = float(getattr(self.eco, "cell_edge_m", 0.0) or 0.0) or None

        climate_events = climate.step_climate(
            st,
            None,
            self.chem,
            st.planet,
            self.tick,
            dt_s=dt_s,
            cell_edge_m=cell_edge_m,
            seed=int(self.cfg.seed),
            fuel_mol=fuel_mol,
            fuel_cid=fuel_cid if slot is not None else None,
            ox_name="O2",
            insol_factor=insol_factor,
            events=[],
        )

        if slot is not None and np.any(st.fire > 0.0):
            burn_parcels = st.fire / pm
            self.eco.bio[:, slot] = np.maximum(
                self.eco.bio[:, slot] - burn_parcels.astype(self.eco.bio.dtype), 0.0
            )

        h, w = int(self.cfg.height), int(self.cfg.width)
        if isinstance(terrain, dict) and "temperature_K" in terrain:
            terrain["temperature_K"][:] = st.T_air_K.reshape(h, w).astype(terrain["temperature_K"].dtype)
        if getattr(self.eco, "producer_mode", False):
            self.eco._producer_T = np.ascontiguousarray(
                np.maximum(st.T_air_K / planet_gen.T_REF_K, 1e-6), dtype=np.float64
            )

        for ev in climate_events:
            typ = ev.get("type")
            cell = int(ev.get("cell", -1))
            if cell < 0:
                continue
            cx, cy = cell % w, cell // w
            if typ == "lightning":
                self.events.append({
                    "tick": int(self.tick),
                    "type": "lightning",
                    "cell": cell,
                    "cx": cx,
                    "cy": cy,
                    "cape_J_kg": float(ev.get("cape_J_kg", 0.0)),
                    "energy_J": float(ev.get("energy_J", 0.0)),
                })
            elif typ == "fire" and not bool(prev_burning[cell]):
                self.events.append({
                    "tick": int(self.tick),
                    "type": "fire_start",
                    "cell": cell,
                    "cx": cx,
                    "cy": cy,
                    "fuel_mol": float(ev.get("fuel_mol", 0.0)),
                    "heat_J": float(ev.get("heat_J", 0.0)),
                    "T_K": float(ev.get("T_K", 0.0)),
                })
            elif typ == "extinguish":
                self.events.append({
                    "tick": int(self.tick),
                    "type": "fire_out",
                    "cell": cell,
                    "cx": cx,
                    "cy": cy,
                })
        if len(self.events) > 5000:
            del self.events[:len(self.events) - 5000]

    def _knowledge(self, idx, occupants):
        a = self.a
        handled = False
        for layer in getattr(self, "layers", []):
            if layer.exchange_phase():
                handled = True
        if not handled:
            # Keep the same cell/member order, filtering deaths with one array read.
            occupied = sorted(occupants)
            groups = [occupants[cell] for cell in occupied]
            members = np.asarray([j for group in groups for j in group], dtype=np.int64)
            live = a['alive'][members]
            cells = np.repeat(np.asarray(occupied, dtype=np.int64), [len(g) for g in groups])[live]
            members = members[live]
            offsets = np.r_[0, np.cumsum(np.bincount(cells, minlength=self.eco.n_cells))]
            start = 0
            while start < len(idx):
                start, i, repository, compress, sender, count = _knowledge_chunk(idx, start,
                    offsets, members, a['alive'], a['id'], a['x'], a['y'], self.cfg.width,
                    a['genome'], a['energy'], a['last_action'], a['is_player'], a['m_kind'],
                    a['m_subj'], a['m_val'], a['m_conf'], a['m_stamp'], a['m_src'], a['m_hops'],
                    self.tick, self.rng)
                if i < 0:
                    break
                if count:
                    self.messages.append(dict(tick=self.tick, sender=int(sender), count=int(count)))
                    self.messages = self.messages[-50:]
                if repository:
                    block = (int(a["y"][i]) // 8) * ((self.cfg.width + 7) // 8) + int(a["x"][i]) // 8
                    repo = self.repos[block]
                    slot = knowledge.publication_slot(a['m_kind'], a['m_conf'], i)
                    if slot >= 0:
                        kind, subj = int(a["m_kind"][i, slot]), int(a["m_subj"][i, slot])
                        found, val, conf = repo.query(kind, subj, self.tick)
                        if found:
                            knowledge.mem_write(a, i, kind, subj, val, conf * 0.9, self.tick)
                        repo.publish(kind, subj, a["m_val"][i, slot], float(a["m_conf"][i, slot]),
                                     self.tick, int(a["id"][i]))
                if compress:
                    knowledge.compress(a, i, self.tick)
        # Upkeep belongs to contributors, even between their decision turns.
        present = np.flatnonzero(a['alive'])
        id_index = dict(zip(a['id'][present].tolist(), present.tolist()))
        for repo in self.repos:
            repo.decay_unsupported(self.tick)
            contributors = set().union(*(e["contributors"] for e in repo.entries.values())) if repo.entries else set()
            living = [id_index[k] for k in sorted(contributors) if k in id_index]
            if living:
                cost = repo.upkeep_cost() / len(living)
                # One repository charges distinct agents independently. Round
                # each store to float32 exactly as scalar _pay does, and keep
                # repository order for agents contributing to multiple repos.
                before = a['energy'][living].astype(np.float64)
                a['energy'][living] = np.maximum(0.0, before - max(0.0, cost))
                self.energy_heat += float(np.sum(before - a['energy'][living].astype(np.float64)))
        if 'body' in a:
            # Conditional nutrient-memory adapter, using the existing social
            # encounter rate and trust. Generic K_PLACE/K_RECIPE transfer above
            # already preserves their categorical resource/recipe ids.
            for ii in idx:
                i = int(ii)
                if not a['alive'][i]:
                    continue
                mates = [j for j in occupants.get(self._cell(i), ()) if j != i and a['alive'][j]]
                if mates and self.rng.random() < genetics.gene(a, i, G_SOCIAL) * .1:
                    j = int(mates[int(self.rng.integers(len(mates)))])
                    knowledge.exchange_body(a, i, j, self.tick, genetics.gene(a, i, G_TRUST))

    def _body_assimilate(self):
        """Assimilate known carried elemental nutrients toward 2 * body_birth.

        In multicellular / whole-organism physiology, intracellular anabolism
        incorporates multiple circulating nutrients currently held in the
        organism's inventory rather than building only one chemical element per
        behavioral action cycle while first-order turnover decays the other
        elements simultaneously. Only elements already known as nutrient routes
        in `body_m_cid` are absorbed, never unknown compounds, and mandatory
        basal maintenance energy (`body_step_work` or `base_metab`) is kept intact.
        """
        from .knowledge import DEFAULT_DECAY

        a, E = self.a, int(self.cfg.n_elements)
        alive = np.flatnonzero(a['alive'])
        if not len(alive):
            return
        need_mat = np.maximum(2 * a['body_birth'][alive, :E] - a['body'][alive, :E], 0.0)
        has_need = need_mat.any(axis=1)
        has_inv = ((a['inv_cid'][alive] >= 0) & (a['inv_cid'][alive] < E) & (a['inv_qty'][alive] > 0)).any(axis=1)
        candidates = alive[has_need & has_inv]
        if not len(candidates):
            return
        mass = self.body_mass
        k_syn = float(self.body_k_syn)
        changed = []
        for ii in candidates.tolist():
            reserve = float(self.body_step_work[ii])
            if reserve <= 0.0:
                reserve = float(self.cfg.base_metab)
            if float(a['energy'][ii]) <= reserve:
                continue
            need = np.maximum(2 * a['body_birth'][ii, :E] - a['body'][ii, :E], 0.0)
            bm_cid = a['body_m_cid'][ii]
            bm_rec = a['body_m_recipe'][ii]
            bm_conf = a['body_m_conf'][ii]
            bm_st = a['body_m_stamp'][ii]
            known_elems = set()
            for s in range(len(bm_cid)):
                c = int(bm_cid[s])
                if 0 <= c < E and bm_rec[s] < 0 and bm_conf[s] > 0:
                    age = max(0, int(self.tick) - int(bm_st[s]))
                    if float(bm_conf[s]) * float(np.exp(-DEFAULT_DECAY * age)) > 0.0:
                        known_elems.add(c)
            if not known_elems:
                continue
            used_any = False
            for c in sorted(known_elems):
                if need[c] <= 0.0:
                    continue
                have = float(inv.total_qty(a, ii, c))
                if have <= 0.0:
                    continue
                take = min(have, float(need[c]))
                unit_cost = k_syn * float(mass[c])
                before_e = float(a['energy'][ii])
                free_e = max(0.0, before_e - reserve)
                if unit_cost > 0.0:
                    afford = free_e / unit_cost
                    if take > afford:
                        take = afford
                if take <= 1e-15:
                    continue
                removed = float(inv.remove(a, ii, c, take))
                if removed <= 0.0:
                    continue
                work = unit_cost * removed
                a['body'][ii, c] += removed
                new_e = max(0.0, before_e - work)
                a['energy'][ii] = new_e
                self.energy_heat += before_e - float(a['energy'][ii])
                self.exchange_audit.discard(int(a['id'][ii]), c, removed)
                used_any = True
            if used_any:
                changed.append(ii)
        if changed:
            self._body_refresh(np.array(changed, dtype=np.int64))

    def has_sexes(self) -> bool:
        """Return True when sexual reproduction/SocialLayer is active."""
        if getattr(self, "sexes_enabled", False) or getattr(self.cfg, "sexes", False):
            return True
        return any(type(l).__name__ == "SocialLayer" for l in getattr(self, "layers", ()))

    def kin_r(self, i: int, j: int, depth: int = 3) -> float:
        """Coefficient of relatedness between agent rows i and j up to `depth` generations."""
        pedigree = getattr(self, "pedigree", None)
        if pedigree is None:
            pedigree = {}
        return genetics.kin_r(pedigree, int(self.a["id"][int(i)]), int(self.a["id"][int(j)]), depth=depth)

    def _body_births(self, occupants, actions=None):
        a = self.a
        alive = np.flatnonzero(a['alive'])
        free = np.flatnonzero(~a['alive'] & ~a['is_player'])
        room, slot = max(0, self.active_limit - len(alive)), 0
        if not hasattr(self, "pedigree"):
            self.pedigree = {}
        if not hasattr(self, "parents_pair") or self.parents_pair.shape[0] != len(a['alive']):
            self.parents_pair = np.full((len(a['alive']), 2), -1, dtype=np.int64)

        def work_for(genome, x, y, energy):
            if getattr(self.eco, 'physical_units', False):
                for layer in self.layers:
                    if hasattr(layer, 'passable') and not bool(np.asarray(layer.passable(x, y)).flat[0]):
                        # Previewed child locations must be habitable. An
                        # unaffordable finite quote refuses without committing
                        # inheritance/RNG or creating a child in deep water.
                        return np.nextafter(float(energy), np.inf)
            exposure = self.eco.toxicity(y * self.cfg.width + x) * (1 - float(genome[G_TOXRES]) / 255)
            overhead_unit = self.cfg.base_metab if getattr(self.eco, 'physical_units', False) else 1.0
            return (self.cfg.base_metab * (0.7 + 0.6 * float(genome[G_METAB]) / 255)
                    + overhead_unit * (float(genetics.gene_cost(genome[None, :])[0]) + 0.1 * exposure)
                    + .002 * max(0, energy - 80 * self.cfg.base_metab))

        if self.has_sexes():
            from . import sexgen
            social_layer = next((l for l in getattr(self, "layers", ()) if hasattr(l, "sex_chr")), None)
            if social_layer is None or not actions:
                return
            for i, d in actions.items():
                i = int(i)
                if room <= 0 or slot >= len(free):
                    break
                if d.get("act") != A_MATE or not a['alive'][i] or a['health'][i] <= 0:
                    continue
                sex_i = int(sexgen.determine_sex(social_layer.sex_chr[i]))
                target_id = d.get("target_id")
                mates = [
                    int(j) for j in occupants.get(self._cell(i), ())
                    if j != i and a['alive'][j] and a['health'][j] > 0
                    and int(sexgen.determine_sex(social_layer.sex_chr[j])) != sex_i
                ]
                if not mates:
                    continue
                if target_id is not None:
                    mates.sort(key=lambda j: (0 if int(a['id'][j]) == int(target_id) else 1))
                for mate in mates:
                    sex_j = int(sexgen.determine_sex(social_layer.sex_chr[mate]))
                    s_i, s_j = sexgen.parental_investment_shares(sex_i, sex_j)
                    child = int(free[slot])
                    if genetics.reproduce_body_sexual(
                        a, i, mate, child, self.rng, self.tick, self.cfg,
                        self.body_profiles, self.body_mass, work_for,
                        share_i=s_i, share_j=s_j,
                    ):
                        self.births += 1; self._window_births += 1
                        slot += 1; room -= 1
                        self.body_step_work[child] = 0
                        self.body_move_work[child] = getattr(self, 'body_walk_work', 0.1 * self.cfg.base_metab)
                        self._body_refresh(np.array([i, mate, child]))
                        p1_id, p2_id = int(a['id'][i]), int(a['id'][mate])
                        cid_num = int(a['id'][child])
                        self.pedigree[cid_num] = (p1_id, p2_id)
                        self.parents_pair[child, 0] = p1_id
                        self.parents_pair[child, 1] = p2_id
                        for layer in getattr(self, "layers", []):
                            layer.on_birth(child, i, mate)
                        if getattr(self.cfg, "blocks", False):
                            self._block_inherit(child, i, mate)
                        self._event('birth', child, dict(
                            parent=p1_id, parent2=p2_id, parents=[p1_id, p2_id],
                            body_gene=int(a['body_gene'][child]),
                        ))
                        break
            return

        fertile = alive[(a['body'][alive] >= 2 * a['body_birth'][alive]).all(axis=1)]
        for i in fertile:
            if room <= 0 or slot >= len(free):
                break
            mates = [j for j in occupants.get(self._cell(i), ()) if j != i and a['alive'][j]]
            mate = mates[0] if mates else None
            child = int(free[slot])
            if genetics.reproduce_body(a, int(i), mate, child, self.rng, self.tick, self.cfg,
                                       self.body_profiles, self.body_mass, work_for):
                self.births += 1; self._window_births += 1
                slot += 1; room -= 1
                self.body_step_work[child] = 0
                self.body_move_work[child] = getattr(self, 'body_walk_work', 0.1 * self.cfg.base_metab)
                self._body_refresh(np.array([int(i), child]))
                p1_id = int(a['id'][i])
                p2_id = int(a['id'][mate]) if mate is not None else -1
                cid_num = int(a['id'][child])
                self.pedigree[cid_num] = (p1_id, p2_id)
                self.parents_pair[child, 0] = p1_id
                self.parents_pair[child, 1] = p2_id
                if getattr(self.cfg, "blocks", False):
                    self._block_inherit(child, int(i), mate)
                self._event('birth', child, dict(parent=p1_id, body_gene=int(a['body_gene'][child])))

    def _clear_market(self, members):
        if getattr(self.cfg, "decider", "legacy") == "energy":
            return self._clear_market_energy(members)
        a = self.a
        offerers = [i for i in members if self._offers.get(i, {}).get("act") == A_OFFER]
        acceptors = [i for i in members if i in self._offers]
        trades, used = [], set()
        for p in acceptors:
            d = self._offers[p]
            if not a["is_player"][p] or "give" not in d:
                continue
            cid, limit = d["give"]
            want = d.get("want")
            used.add(p)  # An unmatched explicit order cannot become a generic one.
            if (not isinstance(cid, (int, np.integer)) or not 0 <= cid < self.chem.n_compounds
                    or not np.isfinite(limit) or limit <= 0):
                continue
            for j in acceptors:
                if j in used or (p not in offerers and j not in offerers):
                    continue
                if want is not None and inv.total_qty(a, j, want) <= 0:
                    continue
                escrow = []
                for trader, allowed, maximum in ((p, cid, float(limit)), (j, want, float("inf"))):
                    for slot in range(INV_SLOTS):
                        c, q = int(a["inv_cid"][trader, slot]), float(a["inv_qty"][trader, slot])
                        if c < 0 or q <= 0:
                            continue
                        keep = min(q, maximum) if allowed is None or allowed == c else 0.0
                        if q > keep:
                            age = float(a["inv_age"][trader, slot])
                            escrow.append((trader, c, inv.remove(a, trader, c, q - keep), age))
                try:
                    batch = self.market.clear_cell(a, [p] if p in offerers else [j],
                                                   [j] if p in offerers else [p], self.tick,
                                                   self.rng, self._properties, knowledge)
                finally:
                    for trader, c, q, age in escrow:
                        self._put(trader, c, q, age)
                if batch:
                    trades.extend(batch)
                    used.add(j)
                    given = batch[0].a_qty if batch[0].a_id == int(a["id"][p]) else batch[0].b_qty
                    self._offers[p]["give"] = (cid, max(0.0, float(limit) - given))
                    break
        trades.extend(self.market.clear_cell(a, [i for i in offerers if i not in used],
                                             [i for i in acceptors if i not in used], self.tick,
                                             self.rng, self._properties, knowledge))
        return trades

    def _clear_market_energy(self, members):
        """One-action energy barter (decider == "energy" only; legacy untouched).

        An OFFER (or ACCEPT) decision carries the chooser's proposal
        (give_cid/qty, want_cid/qty, target_id). Each proposer is matched to
        a co-located living partner (preferred target first, anyone else in
        the cell otherwise); the partner evaluates the proposal immediately
        with ITS beliefs and accepts iff
        gamma_j*Xi_j(give, q) - Xi_j(want, r) > 0, where Xi is the same
        believed exergy decide_energy values offers with. No ACCEPT choice is
        required of the partner. Goods move exactly via atomic inv
        remove/add with mass verification; the caller audits/counts the
        returned Trade tuples exactly like legacy trades."""
        from .decide_energy import belief_unit_yield
        from .decide_energy import body_snapshot
        from .market import Trade
        a = self.a
        tick = int(self.tick)
        trades = []
        used = set()
        # One frozen snapshot per agent per clearing: beliefs never change
        # mid-clearing, and committed agents leave `used`, so repeats are exact.
        # A decider whose inputs did not change since the decision (not in
        # sim._snap_dirty) reuses its decision-time snapshot object, so every
        # downstream value is identical.
        decide_cache = getattr(self, '_decide_snaps', None)
        snap_dirty = getattr(self, '_snap_dirty', None)
        snap_cache = {}
        def _snap(x):
            if (decide_cache is not None and snap_dirty is not None
                    and x not in snap_dirty and x in decide_cache):
                return decide_cache[x]
            s = snap_cache.get(x)
            if s is None:
                s = snap_cache[x] = body_snapshot(self, x)
            return s
        proposers = [int(i) for i in members
                     if a["alive"][i] and int(i) in self._offers
                     and self._offers[int(i)].get("act") in (A_OFFER, A_ACCEPT)
                     and "give_cid" in self._offers[int(i)]]
        for p in [proposers[k] for k in self.rng.permutation(len(proposers))]:
            if p in used or not a["alive"][p]:
                continue
            d = self._offers.get(p, {})
            g, q = int(d["give_cid"]), float(d["give_qty"])
            h, r = int(d["want_cid"]), float(d["want_qty"])
            is_gift = (r == 0.0)
            if not (0 <= g < self.chem.n_compounds and q > 0 and np.isfinite(q + r) and r >= 0):
                continue
            if not is_gift and not (0 <= h < self.chem.n_compounds and g != h):
                continue
            if float(inv.total_qty(a, p, g)) < q:
                continue
            xp, yp = int(a["x"][p]), int(a["y"][p])
            cands = [int(j) for j in members
                     if int(j) != p and int(j) not in used and a["alive"][j]
                     and int(a["x"][j]) == xp and int(a["y"][j]) == yp
                     and (is_gift or float(inv.total_qty(a, int(j), h)) >= r)]
            if not cands:
                continue
            want_id = d.get("target_id")
            cands.sort(key=lambda j: (0 if int(a["id"][j]) == want_id else 1))
            pedigree = getattr(self, "pedigree", None)
            for j in cands:
                r_pj = genetics.kin_r(pedigree, int(a["id"][p]), int(a["id"][j]), depth=3) if pedigree else 0.0
                if is_gift and r_pj <= 0.0:
                    continue
                if 'body' in a:
                    # Both agents freeze their own current beliefs and prices.
                    # No proposer reads the partner's body to construct an offer.
                    batched = getattr(self, '_body_market_surplus', {}) if getattr(self, 'body_batch', False) else {}
                    if not is_gift and (p, p) in batched and (p, j) in batched:
                        sp, sj = batched[p, p], batched[p, j]
                    else:
                        ps, js = _snap(p), _snap(j)
                        if is_gift:
                            sp = ps.exchange(inv.contents(a, p), g, q, None, 0.0)
                            sj = js.exchange(inv.contents(a, j), None, 0.0, g, q)
                        else:
                            sp = ps.exchange(inv.contents(a, p), g, q, h, r)
                            sj = js.exchange(inv.contents(a, j), h, r, g, q)
                    sp_eff = sp + r_pj * sj if r_pj > 0.0 else sp
                    sj_eff = sj + r_pj * sp if r_pj > 0.0 else sj
                    if sp_eff <= 0 or sj_eff <= 0:
                        reason = 'proposer_nonpositive' if sp_eff <= 0 else 'partner_nonpositive'
                        self.body_rejections[reason] = self.body_rejections.get(reason, 0) + 1
                        self._event('body_trade_rejected', p, dict(partner=int(a['id'][j]), reason=reason,
                                                                 surplus=[sp, sj], q=q, r=r, cids=[g, h]))
                        continue
                    if (sum(inv.contents(a, p).values()) - q + r > genetics.trait(a['genome'][p], G_CARRY)
                            or sum(inv.contents(a, j).values()) - r + q > genetics.trait(a['genome'][j], G_CARRY)):
                        self.body_rejections['trade_capacity'] = self.body_rejections.get('trade_capacity', 0) + 1
                        continue
                else:
                    if is_gift:
                        continue
                    try:
                        yg, _ = belief_unit_yield(a, j, g, self.chem._features[g], tick)
                        yh, _ = belief_unit_yield(a, j, h, self.chem._features[h], tick)
                    except Exception:
                        continue
                    gamma_j = float(genetics.trait(a["genome"][j], G_TIMEPREF))
                    eff_j = min(0.95, 0.8 * float(genetics.trait(a["genome"][j], G_ASSIM)))
                    if eff_j * (gamma_j * q * yg - r * yh) <= 0:
                        continue
                pre = {}
                for c, v in list(inv.contents(a, p).items()) + list(inv.contents(a, j).items()):
                    pre[c] = pre.get(c, 0.0) + v
                fields = ("inv_cid", "inv_qty", "inv_age")
                saved = {key: a[key][[p, j]].copy() for key in fields}
                committed = False
                try:
                    sg = np.flatnonzero(a["inv_cid"][p] == g)
                    age_g = float(a["inv_age"][p, sg[0]]) if sg.size else 0.0
                    age_h = 0.0
                    if not is_gift:
                        sh = np.flatnonzero(a["inv_cid"][j] == h)
                        age_h = float(a["inv_age"][j, sh[0]]) if sh.size else 0.0
                    got_p, got_j = 0.0, 0.0
                    while got_p < q:
                        rm = inv.remove(a, p, g, q - got_p)
                        if rm <= 0:
                            break
                        got_p += rm
                    if not is_gift:
                        while got_j < r:
                            rm = inv.remove(a, j, h, r - got_j)
                            if rm <= 0:
                                break
                            got_j += rm
                    ok = got_p >= q and (is_gift or got_j >= r)
                    if ok and not is_gift:
                        ok = inv.add(a, p, h, got_j, age_h) == got_j
                    if ok:
                        ok = inv.add(a, j, g, got_p, age_g) == got_p
                    if ok:
                        post = {}
                        for c, v in list(inv.contents(a, p).items()) + list(inv.contents(a, j).items()):
                            post[c] = post.get(c, 0.0) + v
                        ok = (set(pre) == set(post)
                              and all(np.isclose(pre[c], post[c], rtol=2e-7, atol=1e-9)
                                      for c in pre))
                    if ok:
                        committed = True
                        cell = int(a["y"][p]) * self.cfg.width + int(a["x"][p])
                        trades.append(Trade(tick, cell, int(a["id"][p]), int(a["id"][j]),
                                            g, got_p, h, got_j))
                finally:
                    if not committed:
                        for key in fields:
                            a[key][[p, j]] = saved[key]
                if committed:
                    if 'body' in a:
                        ps, js = _snap(p), _snap(j)
                        record = dict(tick=tick, ids=[int(a['id'][p]), int(a['id'][j])],
                                      cids=[g, h], quantities=[q, r], surplus=[float(sp), float(sj)],
                                      kin_r=float(r_pj), is_kin_gift=bool(is_gift),
                                      limiting=[int(ps.limiting), int(js.limiting)],
                                      prices=[ps.prices.tolist(), js.prices.tolist()],
                                      # Predicted deficits only; realized intake is logged separately.
                                      incoming_deficit_atoms=[float(ps.deficit[h]) if (not is_gift and h < self.cfg.n_elements) else 0.,
                                                              float(js.deficit[g]) if g < self.cfg.n_elements else 0.])
                        self.body_trade_log.append(record)
                        self._event('body_trade', p, record)
                    used.update((p, j))
                    break
        return trades

    def step(self):
        if getattr(self, "diurnal_cycle", False):
            for layer in getattr(self, "layers", ()):
                if hasattr(layer, "update_diurnal_insolation"):
                    layer.update_diurnal_insolation(self.tick + 1)
        _is_form = getattr(self, "thermodynamics", "legacy") == "formation"
        if _is_form:
            # Exactly one per-cell solar work budget, before any before_step hook.
            self.eco.open_solar_budget()
        for layer in getattr(self, "layers", []):
            layer.before_step()
        started = time.perf_counter()
        self.tick += 1
        a = self.a
        self._properties.refresh()
        if _is_form:
            if 'body' in a:
                self._body_boundary_step()
            self.eco.step(self.tick)
        else:
            # Unused sunlight and environmental reaction losses are dissipated.
            chemical_before = self._chemical_energy_local_ecology()
            self.eco.step(self.tick)
            self.energy_heat += self.eco.n_cells * self.eco.sunlight - (
                self._chemical_energy_local_ecology() - chemical_before)
        if getattr(self, "climate_state", None) is not None:
            self._step_climate()
        for cid in np.unique(self.eco.waste_cid):
            if cid >= self.cfg.n_elements:
                self._note(int(cid))
        alive = np.flatnonzero(a["alive"])
        if 'body' in a:
            self.body_agent_ticks += len(alive)
        deciders = alive[(self.tick + a["id"][alive]) % self.decide_period == 0]
        if len(alive) > self.active_limit and deciders.size:
            # Rotate within this turn's eligible cohort. Rotating all alive
            # rows before the modulo filter can permanently skip some ids.
            budget = max(1, int(np.ceil(len(deciders) * self.active_limit / len(alive))))
            offset = ((self.tick // self.decide_period) * budget) % len(deciders)
            deciders = np.roll(deciders, -offset)[:budget]
        if self.player is not None and a["alive"][self.player] and self.player not in deciders:
            if (self.tick + a["id"][self.player]) % self.decide_period == 0:
                deciders = np.append(deciders, self.player)
        self._observe_batch(deciders)
        autonomous = deciders[~a["is_player"][deciders]]
        # Fresh per-tick snapshot store: market reuses a decider's portfolio
        # only when its inputs cannot have changed since the decision (see
        # _snap_dirty below). Cleared every tick; never crosses ticks.
        self._decide_snaps = {}
        if getattr(self.cfg, "blocks", False):
            actions = self._block_choose(autonomous)
        elif getattr(self.cfg, "decider", "legacy") == "energy":
            from .decide_energy import choose as _choose_energy
            actions = _choose_energy(self, autonomous)
        else:
            actions = self._choose(autonomous)
        for i in deciders[a["is_player"][deciders]]:
            d = self._player_action
            self._player_action = None
            if d is None:
                if getattr(self, 'player_autopilot', False):
                    d = self._choose(np.array([i]))[int(i)]
                else:
                    d = next((action for condition, action in self.player_rules if self._condition(i, condition)), dict(act=A_REST))
            d = self._resolve_player_rule(i, d)
            actions[int(i)] = dict(d)
        # Moves resolve first; all interactions use the new cell.
        for i, d in actions.items():
            act = int(d.get("act", A_REST))
            a["last_action"][i] = act
            self.action_counts[act] += 1
            if hasattr(self, "_agent_target_x"):
                self._agent_target_x[i] = int(a["x"][i])
                self._agent_target_y[i] = int(a["y"][i])
            if act in (A_OFFER, A_ACCEPT):
                self._offers[i] = dict(d)
            else:
                self._offers.pop(i, None)
            if act == A_MOVE:
                dx, dy = d.get("dir", (0, 0))
                dx, dy = int(np.sign(dx)), int(np.sign(dy))
                if dx and dy:
                    dy = 0
                x0, y0 = int(a["x"][i]), int(a["y"][i])
                nx = min(self.cfg.width - 1, max(0, x0 + dx))
                ny = min(self.cfg.height - 1, max(0, y0 + dy))
                if hasattr(self, "_agent_target_x"):
                    self._agent_target_x[i] = nx
                    self._agent_target_y[i] = ny
                passable = True
                for layer in getattr(self, "layers", []):
                    p = layer.passable(np.array([nx]), np.array([ny]))
                    if not bool(np.asarray(p)[0]):
                        passable = False
                        break
                if 'body' in a:
                    # Fractional functionality bounds attainable movement using
                    # the inherited speed trait, without reducing maintenance.
                    capability = min(1., self.body_phi[i] * genetics.trait(a['genome'][i], G_SPEED))
                    passable = passable and self.rng.random() < capability
                if passable:
                    a["x"][i] = nx
                    a["y"][i] = ny
                    if dx or dy:
                        mult = 1.0
                        if getattr(self, "layers", None):
                            load = float(a["inv_qty"][i].sum())
                            idx_arr = np.array([i], dtype=np.int64)
                            for layer in self.layers:
                                m = layer.move_cost_multiplier(idx_arr, x0, y0, nx, ny, load)
                                mult *= float(np.asarray(m)[0])
                        actual_move_work = 0.1 * self.cfg.base_metab * mult
                        if 'body' in a and hasattr(self, 'body_walk_work'):
                            actual_move_work = self.body_walk_work * mult
                        self._pay(i, actual_move_work)
                        if 'body' in a:
                            self.body_move_work[i] = actual_move_work
        occupants = {}
        locations = a['y'][alive].astype(np.int32) * self.cfg.width + a['x'][alive]
        for i, cell in zip(alive.tolist(), locations.tolist()):
            occupants.setdefault(cell, []).append(i)
        harvest_observations = []
        for i, d in actions.items():
            if d["act"] != A_HARVEST:
                continue
            kind, target = d.get("target", ("bio", 0))
            amount = max(0, min(float(d.get("qty", 8)), genetics.trait(a["genome"][i], G_CARRY)
                                - float(a["inv_qty"][i].sum())))
            if not np.isfinite(amount):
                continue
            if getattr(self, "layers", None):
                for layer in self.layers:
                    hm = layer.harvest_multiplier(np.array([i], dtype=np.int64))
                    amount *= float(np.asarray(hm)[0])
            if 'body' in a:
                amount *= self.body_phi[i]
            if kind == "elem" and 0 <= target < self.cfg.n_elements:
                # Preserve food carrying room; minerals cannot be eaten.
                raw = float(a["inv_qty"][i, (a["inv_cid"][i] >= 0)
                            & (a["inv_cid"][i] < self.cfg.n_elements)].sum())
                if 'body' not in a:
                    amount = min(amount, max(0, 0.35 * genetics.trait(a["genome"][i], G_CARRY) - raw))
                cid, q = int(target), self.eco.harvest(self._cell(i), int(target), amount)
            elif kind == "bio" and target in (0, 1):
                cid, q = int(self.eco.bio_cids[target]), self.eco.harvest_bio(self._cell(i), int(target), amount)
            elif kind == 'waste' and isinstance(target, (int,np.integer)):
                slots = np.flatnonzero(self.eco.waste_cid[self._cell(i)] == target)
                if not slots.size:
                    continue
                slot = int(slots[0])
                cell = self._cell(i)
                cid, q = int(target), min(amount, float(self.eco.waste_qty[cell,slot]))
                self.eco.waste_qty[cell,slot] = max(0., float(self.eco.waste_qty[cell,slot])-q)
                if self.eco.waste_qty[cell,slot] == 0:
                    self.eco.waste_cid[cell,slot] = -1
            else:
                continue
            self._put(i, cid, q)
            if q:
                harvest_observations.append((i, cid))
                if kind == 'waste':
                    self._event('recover', i, dict(cid=cid, qty=q))
        self._learn_props(harvest_observations)
        for i, d in actions.items():
            if d["act"] in (A_REACT, A_EXPLORE):
                self._reaction(i, d)
        # Agents whose resolution above mutated snapshot inputs (position,
        # energy, cargo, body memory) need fresh market portfolios; everyone
        # else reuses the snapshot built at decision time. Invest/consume/
        # seize resolve after the market, rest/store/tell/imitate/mate and
        # offers never mutate these inputs, so they stay clean.
        self._snap_dirty = {i for i, d in actions.items()
                            if d.get("act") in (A_MOVE, A_HARVEST, A_REACT, A_EXPLORE)}
        parallel_cells = ('body' in a and getattr(self, 'cell_parallel', False)
                          and self.cfg.decider == 'energy')
        if parallel_cells:
            from .cell_parallel import clear_market
            clear_market(self, occupants)
        elif ('body' in a and getattr(self, 'body_batch', False)
              and not self.has_sexes() and not getattr(self, 'record_decision_trace', False)):
            from .body_batch import prepare_market
            prepare_market(self, [i for members in occupants.values()
                                  if any(j in self._offers for j in members) for i in members])
        for members in occupants.values():
            if parallel_cells:
                break
            if not any(i in self._offers for i in members):
                continue
            trades = self._clear_market(members)
            self.trades_window.extend(trades)
            self.trades_total += len(trades)
            for trade in trades:
                self.exchange_audit.trade(trade)
        if 'body' in a and getattr(self, 'body_batch', False):
            self._body_market_surplus = {}
        for i, d in actions.items():
            if not a["alive"][i] or d["act"] != A_SEIZE:
                continue
            target = d.get("target_id")
            victims = [j for j in occupants.get(self._cell(i), ()) if j != i and a["alive"][j]
                       and (target is None or int(a["id"][j]) == target)]
            if not victims:
                continue
            j = victims[0]
            result = violence.seize(a, i, j, self.tick, self.rng, self._properties, knowledge, self.cfg)
            self.exchange_audit.seize(self.tick, int(a['id'][i]), int(a['id'][j]), result['loot'],
                nonlethal=not (result['att_dead'] or result['vic_dead']), success=result['outcome'] == 'success')
            self.energy_heat += result["energy_cost"]
            for cid, qty in result["drop"].items():
                self._emit(self._cell(i), cid, qty)
            self._event("seize", i, dict(attacker=int(a["id"][i]), victim=int(a["id"][j]),
                        cell=self._cell(i), loot=result["loot"], outcome=result["outcome"]))
            for k, dead in ((i, result["att_dead"]), (j, result["vic_dead"])):
                if dead:
                    self._die(k, "violence")
        consumption_observations = []
        if parallel_cells:
            from .cell_parallel import consume_body
            consume_body(self, actions)
        for i, d in actions.items():
            if parallel_cells:
                break
            if not a["alive"][i]:
                continue
            if d["act"] == A_CONSUME:
                cid = self._consume(i, d, learn=False)
                if cid is not None:
                    consumption_observations.append((i, cid))
            elif d['act'] == A_INVEST:
                # Study draws from the same RNG: flush meals before its trials.
                self._learn_props(consumption_observations)
                consumption_observations = []
                self._invest(i, d)
            elif d["act"] in (A_REST, A_STORE):
                a["health"][i] = min(1, float(a["health"][i]) + 0.003)
        self._learn_props(consumption_observations)
        if 'body' in a:
            # Fission at the material-feasible instant, before this tick's
            # mandatory loss. A hard 2*b intake cap followed by turnover before
            # testing 2*b would make every physically full parent ineligible.
            # Both equal halves enter the same mandatory maintenance batch.
            self._body_assimilate()
            self._body_births(occupants, actions)
        alive = np.flatnonzero(a["alive"])
        if alive.size:
            genome = a["genome"][alive].astype(np.float64) / 255
            cells = a["y"][alive].astype(np.int32) * self.cfg.width + a["x"][alive]
            waste = self.eco.waste_cid
            unique = np.unique(waste[waste >= 0])
            toxicity = np.zeros(max(self.chem.n_compounds, 1))
            for cid in unique:
                toxicity[cid] = self._properties.properties(cid)[P_TOXICITY]
            amounts = self.eco.waste_qty.astype(np.float64)
            totals = amounts.sum(axis=1)
            toxins = np.divide((toxicity[np.maximum(0, waste)] * amounts).sum(axis=1), totals,
                               out=np.zeros_like(totals), where=totals > 0)
            exposure = toxins[cells] * (1 - genome[:, G_TOXRES])
            skip_metab = any(l.replace_metabolism() for l in getattr(self, "layers", []))
            skip_tox = any(l.replace_toxicity() for l in getattr(self, "layers", []))

            if not skip_tox:
                a["health"][alive] = np.maximum(0, a["health"][alive] - 0.0005 * exposure)

            if not skip_metab and not skip_tox:
                cost = (self.cfg.base_metab * (0.7 + 0.6 * genome[:, G_METAB])
                        + genetics.gene_cost(a["genome"][alive]) + 0.1 * exposure
                        + .002 * np.maximum(0, a['energy'][alive] - 80 * self.cfg.base_metab))
                if 'body' in a and hasattr(self, 'body_work_scale'):
                    cost = self._body_work_batch(alive)
                before = a["energy"][alive].copy()
                a["energy"][alive] = np.maximum(0, before - cost)
                self.energy_heat += float(np.sum(before.astype(np.float64) - a["energy"][alive]))
            elif not skip_metab and skip_tox:
                cost = (self.cfg.base_metab * (0.7 + 0.6 * genome[:, G_METAB])
                        + genetics.gene_cost(a["genome"][alive])
                        + .002 * np.maximum(0, a['energy'][alive] - 80 * self.cfg.base_metab))
                before = a["energy"][alive].copy()
                a["energy"][alive] = np.maximum(0, before - cost)
                self.energy_heat += float(np.sum(before.astype(np.float64) - a["energy"][alive]))
            elif skip_metab and not skip_tox:
                cost = 0.1 * exposure
                before = a["energy"][alive].copy()
                a["energy"][alive] = np.maximum(0, before - cost)
                self.energy_heat += float(np.sum(before.astype(np.float64) - a["energy"][alive]))
            a["age_ticks"][alive] += 1
            if 'body' in a:
                self._body_upkeep(alive, cost)
            else:
                a["sat"][alive] *= 0.99
            a["wealth_peak"][alive] = np.maximum(a["wealth_peak"][alive], a["energy"][alive])
            skip_death = any(l.replace_death_rules() for l in getattr(self, "layers", []))
            if skip_death:
                old_death = np.zeros(len(alive), dtype=bool)
            else:
                ref_days = self.__dict__.get('_ref_life_days')
                if ref_days is None:
                    ref_days = 50.0
                    if getattr(self.eco, 'physical_units', False):
                        # SI worlds: 1 tick is a physical hour, the organism is human-scale; the reference age
                        # is cited life expectancy, not the lab worlds' 50 'days'.
                        from .world_geo import load_world_scale
                        ref_days = 365.25 * float(load_world_scale()['organism']['life_expectancy_years'])
                    self._ref_life_days = ref_days
                lifespans = self.cfg.ticks_per_day * ref_days * (0.6 + genome[:, G_LONGEV])
                if getattr(self, "layers", None):
                    for layer in self.layers:
                        lm = layer.lifespan_multiplier(alive)
                        lifespans = lifespans * np.asarray(lm, dtype=np.float64)
                hazard = -np.expm1(-np.maximum(0, ((a["age_ticks"][alive] + 1) / lifespans) ** 6
                                              - (a["age_ticks"][alive] / lifespans) ** 6))
                old_death = self.rng.random(len(alive)) < hazard
            self._spoil_and_deaths(alive, old_death)
        # A budget limit gates births; it never silently deletes live matter.
        skip_repro = any(l.replace_reproduction() for l in getattr(self, "layers", []))
        if 'body' not in a and not skip_repro:
            alive = np.flatnonzero(a["alive"])
            free = iter(np.flatnonzero(~a["alive"] & ~a["is_player"]))
            room = max(0, self.active_limit - len(alive))
            # Parents can invest a surplus below the feeding target (80). With a
            # 75-unit gate, low-yield foods rarely opened a reproductive window:
            # adults died of age faster than they could replace themselves even
            # beside productive patches. Endowment and birth heat are still paid.
            fertile = alive[(a["energy"][alive] > 55 * self.cfg.base_metab)
                             & (a["age_ticks"][alive] >= 4 * self.cfg.ticks_per_day)]
            for i in fertile:
                if room <= 0:
                    break
                if self.rng.random() >= 0.006 * genetics.trait(a["genome"][i], G_FECUND):
                    continue
                child = int(next(free))
                mates = [j for j in occupants.get(self._cell(i), ()) if j != i and a["alive"][j]]
                mate = mates[0] if mates else None
                if getattr(self, "layers", None):
                    for layer in self.layers:
                        choice = layer.choose_mate(int(i), mates)
                        if choice is not None:
                            mate = None if choice == -1 else int(choice)
                            break
                kf = self.knowledge_inheritance_fraction()
                orig_kf = genetics.KNOWLEDGE_FRACTION
                try:
                    genetics.KNOWLEDGE_FRACTION = kf
                    reproduced = genetics.reproduce(a, int(i), mate, child, self.rng, self.tick, self.cfg)
                finally:
                    genetics.KNOWLEDGE_FRACTION = orig_kf
                if reproduced:
                    self.energy_heat += genetics.BIRTH_COST * self.cfg.base_metab
                    self.births += 1
                    self._window_births += 1
                    room -= 1
                    father = -1 if mate is None else int(mate)
                    for layer in getattr(self, "layers", []):
                        layer.on_birth(int(child), int(i), father)
                    if getattr(self.cfg, "blocks", False):
                        self._block_inherit(child, int(i), mate)
                    self._event("birth", child, dict(parent=int(a["id"][i])))
        self._knowledge(deciders, occupants)
        if self.player is not None and not a["alive"][self.player]:
            self.succeed_player()
        if self.tick % self.metric_every == 0:
            self._snapshot()
        self._budget_elapsed += time.perf_counter() - started
        self._budget_ticks += 1
        if self.tick % 50 == 0:
            self.last_tps = self._budget_ticks / max(self._budget_elapsed, 1e-12)
            if getattr(self.cfg, "auto_budget", False):
                self.regulate(float(getattr(self.cfg, "target_tps", 5)))
            self._budget_elapsed = 0
            self._budget_ticks = 0
        for layer in getattr(self, "layers", []):
            layer.after_step()
        if getattr(self.cfg, "blocks", False):
            self._block_after_step()
        if getattr(self, "thermodynamics", "legacy") == "formation":
            # Export unspent sunlight exactly once after all after_step hooks.
            try:
                self.eco.finalize_solar_budget()
            except Exception:
                pass

    def _chemical_energy_local_ecology(self):
        result = float(np.sum(self.eco.bio.astype(np.float64) * np.array(
            [self.chem.exergy_value(int(c)) for c in self.eco.bio_cids])))
        for cid in np.unique(self.eco.waste_cid):
            if cid >= 0:
                result += self.chem.exergy_value(int(cid)) * float(
                    self.eco.waste_qty[self.eco.waste_cid == cid].sum(dtype=np.float64))
        return result

    def _snapshot(self):
        summary = dict(births=self._window_births, deaths_total=self._window_deaths,
                       deaths_violence=self._window_violent, energy_in_total=self.eco.energy_in_total,
                       energy_out_total=self.energy_heat)
        row = self.metrics.snapshot(self.tick, self.a, self.eco, self.chem, self.trades_window, summary)
        # Metrics uses signed formation energy and excludes biomass energy;
        # expose the simulation's explicit exergy ledger in its energy columns.
        ledger = self.ledger()
        if 'body' in self.a:
            live = np.flatnonzero(self.a['alive'])
            row['body_profile'] = self.body_profile
            row['body_phi_mean'] = float(self.body_phi[live].mean()) if live.size else 0.
            row['body_limiting'] = np.bincount(self.body_limiting[live], minlength=self.cfg.n_elements).tolist()
            row['body_element_error'] = ledger.get('element_error', [])
        row["energy_total"] = ledger["energy_stored"]
        row["energy_balance_err"] = ledger["energy_balance_err"]
        row['energy_agent'] = float(self.a['energy'].sum(dtype=np.float64))
        row['energy_biomass'] = float(np.sum(self.eco.bio.astype(np.float64) * np.array(
            [self.chem.exergy_value(int(c)) for c in self.eco.bio_cids])))
        row['energy_inventory_waste'] = row['energy_total'] - row['energy_agent'] - row['energy_biomass']
        row['interned_compounds'] = self.chem.n_compounds
        row['n_compounds'] = len(self.metrics._created)
        row['assembly_max'] = max((self.chem.assembly_index(c) for c in self.metrics._created), default=0)
        row['new_classes_window'] = sum(self.tick - 256 < t <= self.tick for t in self.metrics._created.values())
        row['trade_volume_share'] = row['most_traded_share']
        row.update(property_belief_metrics(self.a, np.flatnonzero(self.a['alive']), self.chem, self.tick))
        row.update(self.exchange_audit.snapshot(self.tick))
        leader = row['marketable_good_cid']
        atoms, bonds = self.chem.graph(leader) if leader >= 0 else ((), ())
        role = ('none' if leader < 0 else 'staple food' if leader == self.food_cid
                else 'element' if leader < self.cfg.n_elements else 'compound')
        row['most_traded_good'] = '%s cid=%d atoms=%s bonds=%s' % (role, leader, atoms, bonds)
        row['most_traded_good_role'] = role
        row['most_traded_good_exergy'] = self.chem.exergy_value(leader) if leader >= 0 else 0.
        row['most_traded_good_consumed_units'] = getattr(self, '_consumed_by_good', {}).get(leader, 0.)
        row['most_traded_good_consumed_directly'] = row['most_traded_good_consumed_units'] > 0
        row['deaths_cumulative'] = self.deaths
        row['deaths_violence_cumulative_frac'] = self.violent_deaths / max(1, self.deaths)
        for layer in getattr(self, "layers", []):
            try:
                m = layer.metrics()
                if m:
                    row.update(m)
            except Exception:
                pass
        self.metrics.history[-1].update(row)
        self._window_births = self._window_deaths = self._window_violent = 0
        self.trades_window.clear()
        return row

    def regulate(self, target_tps):
        if not np.isfinite(target_tps) or target_tps <= 0:
            raise ValueError("target_tps must be positive")
        ratio = self.last_tps / target_tps if self.last_tps else 1
        if 0.95 <= ratio <= 1.05:
            return self.active_limit
        proposed = round(self.active_limit * min(1.1, max(0.8, ratio)))
        # Integer rounding must not trap a throttled population at limits 1..5.
        if ratio > 1.05:
            proposed = max(self.active_limit + 1, proposed)
        elif ratio < 0.95:
            proposed = min(self.active_limit - 1, proposed)
        self.active_limit = min(self.cfg.max_agents, max(1, proposed))
        return self.active_limit

    def add_player(self):
        if 'body' in self.a:
            i = self._add_body_player()
            if not getattr(self, '_player_rules_initialized', False):
                # Body worlds: the same starter rules exist for manual play, but the player starts on
                # AUTOPILOT (the NPC decision logic, which also weighs element deficits); P switches it off.
                self.player_autopilot = True
                self.player_rules = [
                    ({'energy_lt': 80 * self.cfg.base_metab, 'inv_has': self.food_cid},
                     {'act': A_CONSUME, 'cid': self.food_cid, 'qty': 8}),
                    ({'energy_lt': 80 * self.cfg.base_metab, 'inv_missing': self.food_cid},
                     {'act': A_HARVEST, 'target': ('bio', 0), 'seek_food': True}),
                    ({'health_lt': .9}, {'act': A_REST})]
                self._player_rules_initialized = True
            return i
        if self.player is not None and self.a["alive"][self.player]:
            return self.player
        free = np.flatnonzero(~self.a["alive"])
        if not free.size:
            raise ValueError("no free agent slot for player")
        i = int(free[0])
        new_id = int(self.a["id"].max()) + 1
        for key in AGENT_FIELDS:
            self.a[key][i] = 0
        for key in ("inv_cid", "parent", "attacked_by", "m_src"):
            self.a[key][i] = -1
        self.a["alive"][i] = self.a["is_player"][i] = True
        self.a["id"][i] = new_id
        self.a["born"][i] = self.tick
        self.a["health"][i] = 1
        # Match the initial NPC cohort; successors below use NPC birth energy.
        self.a["energy"][i] = self.rng.uniform(55, 85) * self.cfg.base_metab
        self._energy_boundary += float(self.a["energy"][i])
        self.a["genome"][i] = self.rng.triangular(16, 128, 240, N_GENES).astype(np.uint8)
        self.a["x"][i] = self.rng.integers(self.cfg.width)
        self.a["y"][i] = self.rng.integers(self.cfg.height)
        self.a["l2_b"][i, P_ENERGY_YIELD] = 1
        self.a["l2_b"][i, P_NUTRITION] = 0.5
        self.a["wealth_peak"][i] = self.a["energy"][i]
        self.player = i
        if not getattr(self, '_player_rules_initialized', False):
            self.player_autopilot = False
            self.player_rules = [
                ({'energy_lt': 80 * self.cfg.base_metab, 'inv_has': self.food_cid},
                 {'act': A_CONSUME, 'cid': self.food_cid, 'qty': 8}),
                ({'energy_lt': 80 * self.cfg.base_metab, 'inv_missing': self.food_cid},
                 {'act': A_HARVEST, 'target': ('bio', 0), 'seek_food': True}),
                ({'health_lt': .9}, {'act': A_REST})]
            self._player_rules_initialized = True
        self._event("player_join", i)
        return i

    def _add_body_player(self):
        import copy
        from .body import birth_composition
        a = self.a
        if self.player is not None and a['alive'][self.player]:
            return self.player
        free = np.flatnonzero(~a['alive'])
        if not free.size:
            raise ValueError('no free player slot')
        i = int(free[0]); rng = copy.deepcopy(self.rng); brng = copy.deepcopy(self.body_rng)
        energy = rng.uniform(55, 85) * self.cfg.base_metab
        genome = rng.triangular(16, 128, 240, N_GENES).astype(np.uint8)
        x, y = int(rng.integers(self.cfg.width)), int(rng.integers(self.cfg.height))
        gene = int(brng.integers(256)); birth = birth_composition(gene, self.body_profiles)
        cell = y * self.cfg.width + x
        geo = next((l for l in self.layers if hasattr(l, 'passable')), None)
        if (np.any(self.eco.stock[cell] < birth[:self.cfg.n_elements])
                or (geo is not None and not bool(geo.passable(x, y)))):
            cells = np.arange(self.eco.n_cells)
            cx, cy = cells % self.cfg.width, cells // self.cfg.width
            eligible = np.all(self.eco.stock >= birth[:self.cfg.n_elements], axis=1)
            if geo is not None:
                eligible &= np.asarray(geo.passable(cx, cy), dtype=bool)
            if not eligible.any():
                raise ValueError('player body genesis shortage: no passable cell holds its atoms')
            distance = np.abs(cx-x) + np.abs(cy-y)
            cell = int(np.lexsort((cells, np.where(eligible, distance, np.iinfo(np.int64).max)))[0])
            x, y = cell % self.cfg.width, cell // self.cfg.width
        overhead_unit = self.cfg.base_metab if getattr(self.eco, 'physical_units', False) else 1.0
        demand = (self.cfg.base_metab * (0.7 + 0.6 * float(genome[G_METAB]) / 255)
                  + overhead_unit * (float(genetics.gene_cost(genome[None,:])[0])
                  + .1 * self.eco.toxicity(cell) * (1-float(genome[G_TOXRES])/255))
                  + .002 * max(0, energy-80*self.cfg.base_metab))
        if float(np.max(self._body_turn_fractions(np.array([demand]), birth[None, :]))) >= 1:
            raise ValueError('player physiological step fraction must be less than one')
        new_id = int(a['id'].max()) + 1
        for k in (*AGENT_FIELDS, *BODY_FIELDS):
            a[k][i] = -1 if k in ('inv_cid', 'parent', 'attacked_by', 'm_src', 'body_m_cid', 'body_m_recipe') else 0
        a['alive'][i] = a['is_player'][i] = True
        a['id'][i], a['born'][i], a['health'][i], a['energy'][i] = new_id, self.tick, 1, energy
        a['genome'][i], a['x'][i], a['y'][i] = genome, x, y
        a['body_gene'][i], a['body_birth'][i], a['body'][i] = gene, birth, birth
        a['wealth_peak'][i] = a['energy'][i]
        self.eco.stock[cell] = self.eco.stock[cell].astype(np.float64) - birth[:self.cfg.n_elements]
        self.rng.bit_generator.state, self.body_rng.bit_generator.state = rng.bit_generator.state, brng.bit_generator.state
        self._energy_boundary += float(a['energy'][i])
        self.body_step_work[i], self.body_move_work[i] = 0, getattr(self, 'body_walk_work', .1 * self.cfg.base_metab)
        self._body_refresh(np.array([i]))
        self.player = i
        if getattr(self.cfg, 'established_population', False):
            self._seed_body_history(i)
        self._event('player_join', i)
        return i

    def set_player_action(self, action_dict):
        d = dict(action_dict)
        act = d.get("act", A_REST)
        if not isinstance(act, (int, np.integer)) or not 0 <= act < N_ACTIONS:
            raise ValueError("unknown action")
        d["act"] = int(act)
        self._player_action = d

    def _condition(self, i, condition):
        for key, value in condition.items():
            if key == "energy_lt":
                match = self.a["energy"][i] < value
            elif key == "energy_gt":
                match = self.a["energy"][i] > value
            elif key == "health_lt":
                match = self.a["health"][i] < value
            elif key == "age_gt":
                match = self.a["age_ticks"][i] > value
            elif key in ('inv_has', 'inv_missing'):
                present = inv.total_qty(self.a, i, int(value)) > 0.01
                match = present if key == 'inv_has' else not present
            elif key == 'hungry':
                match = (self.a['energy'][i] < 30 * self.cfg.base_metab) == bool(value)
            else:
                return False
            if not match:
                return False
        return True

    def _resolve_player_rule(self, i, action):
        """Starter harvest can walk to food, using only the player's view.

        Explicit user harvests retain their literal target. No terrain, hidden
        stock, NPC cargo or chemical property truth enters this helper.
        """
        if not action.get('seek_food') or action.get('act') != A_HARVEST:
            return action
        if 'body' in self.a:
            from .decide_energy import choose_body
            return choose_body(self, np.array([i]))[int(i)]
        view = self.player_view()
        x, y = view['x'], view['y']
        if getattr(self, '_player_seek_id', None) != view['id']:
            self._player_seek_id = view['id']
            self._player_food_visits = {}
        self._player_food_visits[(x, y)] = self.tick
        here = next(c for c in view['cells'] if (c['x'], c['y']) == (x, y))
        # A sub-unit harvest followed by a consume spends two decision periods
        # for less than their metabolic cost. Seek a meaningful meal instead.
        # Both biomass pools contain the same edible compound. Estimate the
        # share left after visible competitors harvest, instead of repeatedly
        # walking into a rich but crowded cell and receiving a tiny remainder.
        def meal(cell):
            return max(cell['bio']) / (1 + len(cell['agents']))
        here_meal = meal(here)
        places = [c for c in view['cells'] if meal(c) >= 4]
        best = max(places, key=lambda c: meal(c) /
                   (1 + abs(c['x'] - x) + abs(c['y'] - y)), default=None)
        best_score = (meal(best) / (1 + abs(best['x']-x) + abs(best['y']-y))) if best else 0
        if here_meal >= 4 and here_meal >= best_score:
            result = dict(action)
            result['target'] = ('bio', int(np.argmax(here['bio'])))
            return result
        if places:
            cell = best
            dx, dy = cell['x'] - x, cell['y'] - y
            return {'act': A_MOVE, 'dir': (int(np.sign(dx)), 0) if dx else (0, int(np.sign(dy)))}
        # Explore the least recently visited legal neighbor if this observed
        # patch is depleted. Random walks can bounce between barren cells until
        # a newborn starves; these visits are personal history, not world truth.
        directions = [(dx, dy) for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))
                      if 0 <= x + dx < self.cfg.width and 0 <= y + dy < self.cfg.height]
        if not directions:
            return {'act': A_REST}
        local = {(c['x'], c['y']): c for c in view['cells']}
        direction = min(directions, key=lambda d: (
            self._player_food_visits.get((x + d[0], y + d[1]), -1),
            -local.get((x + d[0], y + d[1]), {}).get('bio', [0])[0]))
        return {'act': A_MOVE, 'dir': direction}

    def succeed_player(self):
        if self.player is None:
            return self.add_player()
        if self.a["alive"][self.player] and self.a["is_player"][self.player]:
            return self.player
        old = self.player
        self._player_action = None
        # Preserve even an intentionally empty/edited ruleset across fallback.
        self._player_rules_initialized = True
        lineage = self._player_dead or (int(self.a["id"][old]), int(self.a["x"][old]),
                                       int(self.a["y"][old]), genetics.trait(self.a["genome"][old], G_PERCEPT))
        parent, x, y, radius = lineage
        self.a["is_player"][:] = False
        alive = np.flatnonzero(self.a["alive"])
        children = alive[(self.a["parent"][alive] == parent)
                         & (np.abs(self.a["x"][alive].astype(int) - x)
                            + np.abs(self.a["y"][alive].astype(int) - y) <= radius)]
        if len(children):
            i = int(children[np.argmax(self.a["energy"][children])])
            self.player = i
            self.a["is_player"][i] = True
        else:
            self.player = None
            i = self.add_player()
            joined_energy = float(self.a['energy'][i])
            self.a["energy"][i] = genetics.CHILD_ENDOWMENT * self.cfg.base_metab
            self._energy_boundary += float(self.a['energy'][i]) - joined_energy
            self.a['wealth_peak'][i] = self.a['energy'][i]
            self.a["parent"][i] = parent
            self.a["x"][i], self.a["y"][i] = x, y
            self.births += 1
            self._window_births += 1
            self._event("birth", i, dict(parent=parent, succession=True))
        self._player_dead = None
        self._event("player_succession", i, dict(parent=parent))
        return i

    def player_view(self):
        if self.player is None:
            return {}
        i, a = self.player, self.a
        x, y = int(a["x"][i]), int(a["y"][i])
        radius = genetics.trait(a["genome"][i], G_PERCEPT)
        visible = set()
        for cy in range(max(0, y - radius), min(self.cfg.height, y + radius + 1)):
            for cx in range(max(0, x - radius), min(self.cfg.width, x + radius + 1)):
                if abs(cx - x) + abs(cy - y) <= radius:
                    visible.add(cy * self.cfg.width + cx)
        kinds = ["empty", "episode", "class", "prop", "place", "trust", "danger", "price", "recipe"]
        slots = []
        for s in np.flatnonzero(a["m_kind"][i] != K_EMPTY):
            kind, subject = int(a["m_kind"][i, s]), int(a["m_subj"][i, s])
            resource = None
            if 'body' in a and kind == K_PLACE:
                subject, resource = divmod(subject, self.cfg.n_elements + 2)
            if kind == K_PLACE and subject not in visible:
                continue
            age = max(0, self.tick - int(a["m_stamp"][i, s]))
            slots.append(dict(kind=kinds[kind], subject=("cell %d,%d" % (subject % self.cfg.width, subject // self.cfg.width)
                              if kind == K_PLACE else "subject %d" % subject), value=a["m_val"][i, s].tolist(),
                              conf_eff=float(a["m_conf"][i, s]) * float(np.exp(-0.002 * age)),
                              age_ticks=age, src=int(a["m_src"][i, s]), hops=int(a["m_hops"][i, s]),
                                subject_id=int(subject)))
            if resource is not None:
                slots[-1]['resource'] = resource
        local = []
        for cell in sorted(visible):
            cy, cx = divmod(cell, self.cfg.width)
            seen = np.flatnonzero(a["alive"] & (a["x"] == cx) & (a["y"] == cy))
            local.append(dict(cell=cell, x=cx, y=cy, stock=self.eco.stock[cell].tolist(),
                              bio=self.eco.bio[cell].tolist(), waste={int(c): float(q) for c, q in
                              zip(self.eco.waste_cid[cell], self.eco.waste_qty[cell]) if c >= 0 and q > 0},
                              agents=[dict(id=int(a["id"][j]), strength=round(genetics.trait(a["genome"][j], G_STRENGTH), 1))
                                      for j in seen if j != i]))
        result = dict(tick=self.tick, id=int(a["id"][i]), alive=bool(a["alive"][i]), x=x, y=y,
                    energy=float(a["energy"][i]), health=float(a["health"][i]), age=int(a["age_ticks"][i]),
                    inv=inv.contents(a, i), traits={name: genetics.trait(a["genome"][i], g) for g, name in enumerate(GENE_NAMES)},
                    knowledge=slots, cells=local, messages=[m.copy() for m in self.messages[-20:]],
                    symbols=(list(self.chem.element_symbols)
                               if getattr(self.chem, "element_symbols", None) is not None else None))
        if 'body' in a:
            result.update(body=a['body'][i].tolist(), body_birth=a['body_birth'][i].tolist(),
                          phi=float(self.body_phi[i]), limiting_element=int(self.body_limiting[i]),
                          effective_health=min(float(a['health'][i]), float(self.body_phi[i])))
        return result

    def save(self, path):
        """Trusted local checkpoints only: state includes a Python pickle."""
        state = {k: v for k, v in self.__dict__.items() if k not in ("a", "market", "_properties", "layers")}
        state["_market_state"] = {k: v for k, v in self.market.__dict__.items() if k != "know"}
        state["_layer_records"] = [(type(l), l.state_dict()) for l in getattr(self, "layers", [])]
        payload = np.frombuffer(pickle.dumps(state, protocol=pickle.HIGHEST_PROTOCOL), dtype=np.uint8)
        with Path(path).open("wb") as stream:
            np.savez_compressed(stream, state=payload, **{"a_" + k: v for k, v in self.a.items()})

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as saved:
            obj = cls.__new__(cls)
            obj.__dict__.update(pickle.loads(saved["state"].tobytes()))
            fields = dict(AGENT_FIELDS)
            if getattr(obj.cfg, 'body_model', 'off') != 'off':
                if getattr(obj, 'body_profile', None) != ('chnops_v1', 1):
                    raise ValueError('unknown body checkpoint profile')
                fields.update(BODY_FIELDS)
            obj.a = {key: (np.full((obj.cfg.max_agents, MEM_SLOTS), -1, dtype=np.int32)
                           if key == 'body_m_recipe' and 'a_'+key not in saved else saved['a_'+key].copy())
                     for key in fields}
        obj.market = Market(obj.chem, knowledge, obj.rng, obj.cfg.width)
        obj.market.__dict__.update(obj.__dict__.pop("_market_state"))
        obj._properties = _Properties(obj.chem)
        obj.market.recipes = obj.reactions
        if not hasattr(obj, 'exchange_audit'):
            # Old checkpoints have no receipt provenance. Start an explicitly
            # empty audit; never infer historical trades from current cargo.
            obj.exchange_audit = ExchangeAudit()
        if not hasattr(obj, 'thermodynamics'):
            obj.thermodynamics = "legacy"
        if not hasattr(obj, '_initial_U'):
            obj._initial_U = 0.0
        if not hasattr(obj, '_block_deposit_boundary'):
            obj._block_deposit_boundary = 0.0
            obj._block_deposit_booked = 0.0
        if not hasattr(obj.chem, 'thermodynamics'):
            obj.chem.thermodynamics = getattr(obj, 'thermodynamics', 'legacy')
        if not hasattr(obj.eco, 'thermodynamics'):
            obj.eco.thermodynamics = getattr(obj, 'thermodynamics', 'legacy')
        if not hasattr(obj.eco, 'overflow'):
            obj.eco.overflow = {}
        if not hasattr(obj.eco, '_solar_budget'):
            obj.eco._solar_budget = None
        if not hasattr(obj.eco, '_formation_export'):
            obj.eco._formation_export = 0.0
        if not hasattr(obj.chem, 'max_atoms'):
            obj.chem.max_atoms = None
        obj._budget_elapsed = 0.0
        obj._budget_ticks = 0
        layer_records = obj.__dict__.pop("_layer_records", None)
        obj._build_layers()
        if layer_records is not None:
            if len(obj.layers) == len(layer_records) and all(type(l) == cls_ for l, (cls_, _) in zip(obj.layers, layer_records)):
                for layer, (_, s) in zip(obj.layers, layer_records):
                    layer.load_state_dict(s)
            else:
                obj.layers = []
                for cls_, s in layer_records:
                    l = cls_(obj)
                    l.load_state_dict(s)
                    obj.layers.append(l)
        return obj
