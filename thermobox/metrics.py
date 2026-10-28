"""Snapshots of population, flows, barter, and diffusion of new compounds.

events may be a summary dict or a sequence of event dicts. Counts births,
deaths_total, deaths_violence are per snapshot window. Individual birth/death
events use type='birth'/'death', with cause='violence' for violent deaths;
seize results are also understood. 'drop'/'waste' are pending cid->qty maps;
mark drop_emitted/waste_emitted True once ecology owns them to avoid recounting.

Optional cumulative mass_influx_total/mass_efflux_total (mass units) override
ecology.influx_total/efflux_total. Energy includes all agent free energy and
formation energy in inventory, ecology waste, and pending drops. Cumulative
energy_in_total/energy_out_total must include heat and metabolic dissipation;
the ecology counters are defaults. Bio has no chemical-energy contract and
therefore contributes no formation energy. Drift is absolute, not relative,
against the first snapshot, adjusted for subsequent counter changes.
"""
from .contracts import *
_BASE_METRIC_KEYS = set(METRIC_KEYS) | {
    "price_cv_cells_recent", "price_cv_pairs", "price_observed_pair_cells",
    "energy_agent", "energy_biomass", "energy_inventory_waste", "interned_compounds",
    "trade_volume_share", "belief_error", "belief_accuracy_confidence",
    "belief_random_error", "belief_l2_accuracy", "belief_kprop_accuracy",
    "belief_samples", "belief_kprop_samples", "marketable_good_cid",
    "retraded_volume", "retraded_volume_cumulative", "marketable_good_recent_cid",
    "most_traded_recent_share", "marketable_good_windows", "marketable_good_stability",
    "marketable_good_retrade_rate", "repeat_seize_pairs", "transfer_without_force",
    "repeat_transfer_pairs", "seizures", "successful_seizures", "nonlethal_seizures",
    "most_traded_good", "most_traded_good_role", "most_traded_good_exergy",
    "most_traded_good_consumed_units", "most_traded_good_consumed_directly",
    "deaths_cumulative", "deaths_violence_cumulative_frac",
}

from . import inventory as inv
from . import knowledge
import csv
from pathlib import Path


def _gini(values):
    values = np.sort(np.maximum(0.0, np.asarray(values, dtype=np.float64)))
    total = values.sum()
    if not values.size or total == 0:
        return 0.0
    n = values.size
    return float(np.clip(2 * np.dot(np.arange(1, n + 1), values) / (n * total)
                         - (n + 1) / n, 0, 1))


def _trade_metrics(trades):
    """Volume share of the largest good and CV of mean prices across cells.

    Each pair is oriented by increasing cid, so reversed barter rows compare
    consistently; prices for unrelated pairs are never mixed.
    """
    volumes, prices = {}, {}
    for trade in trades:
        if isinstance(trade, dict):
            cell = trade["cell"]
            c, q, d, r = (trade[k] for k in ("a_cid", "a_qty", "b_cid", "b_qty"))
        else:
            _, cell, _, _, c, q, d, r = trade
        if q <= 0 or r <= 0:
            continue
        volumes[int(c)] = volumes.get(int(c), 0.0) + float(q)
        volumes[int(d)] = volumes.get(int(d), 0.0) + float(r)
        if c != d:
            key = (int(cell), min(int(c), int(d)), max(int(c), int(d)))
            prices.setdefault(key, []).append(float(r / q if c < d else q / r))
    pairs = {}
    for (_, c, d), values in prices.items():
        pairs.setdefault((c, d), []).append(float(np.mean(values)))
    cvs = [float(np.std(p) / np.mean(p)) for p in pairs.values() if len(p) > 1]
    total = sum(volumes.values())
    return (max(volumes.values()) / total if total else 0.0,
            float(np.mean(cvs)) if cvs else 0.0)


class Metrics:
    """Collect independent scalar snapshot rows and write ASCII reports.

    Novelty reaches adoption at ceil(50% * alive population) distinct reachable
    agent ids. Reachable means currently alive (the contract has no network).
    Explicit adoptions and observed inventory/K_PROP/K_CLASS/K_RECIPE knowledge
    are combined. First crossing times are fixed; the metric averages completed
    classes and is zero until a class reaches the threshold. New-class counts
    cover notes since the previous snapshot (all notes for the first snapshot).
    """

    def __init__(self, cfg):
        self.cfg = cfg
        self.history = []
        self._created = {}
        self._adoptions = {}
        self._spread = {}
        self._last_tick = None
        self._baseline = None

    def note_new_class(self, cid, tick):
        cid, tick = int(cid), int(tick)
        self._created[cid] = min(tick, self._created.get(cid, tick))

    def _assembly_max(self, chem):
        return max((chem.assembly_index(c) for c in range(chem.n_compounds)), default=0)

    def note_adoption(self, cid, agent_id, tick):
        cid, agent_id, tick = int(cid), int(agent_id), int(tick)
        records = self._adoptions.setdefault(cid, {})
        records[agent_id] = min(tick, records.get(agent_id, tick))

    def _novelty(self, tick, a, alive):
        ids = set(int(x) for x in a["id"][alive])
        threshold = (len(ids) + 1) // 2
        for cid, created in self._created.items():
            if created > tick:
                continue
            for i in alive:
                uses = np.any((a["inv_cid"][i] == cid) & (a["inv_qty"][i] > 0))
                knows = np.any(np.isin(a["m_kind"][i], (K_PROP, K_CLASS, K_RECIPE))
                               & (a["m_subj"][i] == cid) & (a["m_conf"][i] > 0)
                               & (a["m_stamp"][i] <= tick))
                if uses or knows:
                    self.note_adoption(cid, a["id"][i], tick)
            times = sorted(max(created, t) for agent_id, t in self._adoptions.get(cid, {}).items()
                           if agent_id in ids and t <= tick)
            if cid not in self._spread and threshold and len(times) >= threshold:
                self._spread[cid] = times[threshold - 1] - created
        return float(np.mean(list(self._spread.values()))) if self._spread else 0.0

    def snapshot(self, tick, a, eco, chem, trades, events):
        tick = int(tick)
        if self._last_tick is not None and tick <= self._last_tick:
            raise ValueError("snapshot ticks must increase")
        records = [] if events is None else ([events] if isinstance(events, dict) else list(events))
        alive = np.flatnonzero(a["alive"])
        births = deaths = violent = 0
        pending = {}
        counters = {}
        for event in records:
            births += int(event.get("births", event.get("type") == "birth"))
            combat_deaths = int(bool(event.get("att_dead"))) + int(bool(event.get("vic_dead")))
            deaths += int(event.get("deaths_total", combat_deaths or (event.get("type") == "death")))
            violent += int(event.get("deaths_violence", combat_deaths or
                                     (event.get("type") == "death" and event.get("cause") == "violence")))
            for name in ("drop", "waste", "pending_drops"):
                if event.get(name + "_emitted", False):
                    continue
                for cid, qty in event.get(name, {}).items():
                    pending[int(cid)] = pending.get(int(cid), 0.0) + float(qty)
            for key in ("mass_influx_total", "mass_efflux_total", "energy_in_total", "energy_out_total"):
                if key in event:
                    counters[key] = float(event[key])

        # Count inventory in dead rows too until their owner transfers it out.
        mass = float(eco.total_mass())
        energy = float(np.sum(a["energy"], dtype=np.float64))
        cids, quantities = a['inv_cid'], a['inv_qty']
        valid = (cids >= 0) & (quantities > 0)
        masses = np.array([chem.mass(c) for c in range(chem.n_compounds)])
        formation = np.array([chem.formation_energy(c) for c in range(chem.n_compounds)])
        mass += float(np.sum(masses[cids[valid]] * quantities[valid].astype(np.float64)))
        energy += float(np.sum(formation[cids[valid]] * quantities[valid].astype(np.float64)))
        for cid, qty in pending.items():
            mass += chem.mass(cid) * qty
            energy += chem.formation_energy(cid) * qty
        if hasattr(eco, "waste_cid") and hasattr(eco, "waste_qty"):
            valid = (eco.waste_cid >= 0) & (eco.waste_qty > 0)
            energy += float(np.sum(formation[eco.waste_cid[valid]]
                                   * eco.waste_qty[valid].astype(np.float64)))
        mi = counters.get("mass_influx_total", float(getattr(eco, "influx_total", 0.0)))
        mo = counters.get("mass_efflux_total", float(getattr(eco, "efflux_total", 0.0)))
        ei = counters.get("energy_in_total", float(getattr(eco, "energy_in_total", 0.0)))
        eo = counters.get("energy_out_total", float(getattr(eco, "energy_out_total", 0.0)))
        if self._baseline is None:
            self._baseline = (mass, energy, mi - mo, ei - eo)
        m0, e0, mf0, ef0 = self._baseline
        share, cv = _trade_metrics(() if trades is None else trades)
        genome = a["genome"][alive].astype(np.float64) / 255.0
        row = dict(
            tick=tick, n_alive=int(alive.size), mass_total=mass,
            mass_drift=float(mass - m0 - (mi - mo - mf0)), energy_total=energy,
            energy_balance_err=float(energy - e0 - (ei - eo - ef0)),
            n_compounds=int(chem.n_compounds),
            assembly_max=self._assembly_max(chem),
            new_classes_window=sum((self._last_tick is None or t > self._last_tick) and t <= tick
                                   for t in self._created.values()),
            gini_energy=_gini(a["energy"][alive]), price_cv_cells=cv,
            deaths_violence_frac=float(violent / deaths) if deaths else 0.0,
            deaths_total=deaths, births=births, pollution_index=float(eco.pollution_index()),
            belief_accuracy=knowledge.belief_accuracy(a, alive, chem, tick),
            novelty_spread_ticks=self._novelty(tick, a, alive),
            gene_diversity=float(np.mean(np.var(genome, axis=0))) if alive.size else 0.0,
            most_traded_share=share,
            mean_age=float(np.mean(a["age_ticks"][alive])) if alive.size else 0.0)
        self.history.append(row.copy())
        self._last_tick = tick
        return row

    def to_csv(self, path):
        seen = set(METRIC_KEYS)
        keys = list(METRIC_KEYS)
        for row in self.history:
            for k in row:
                if k not in seen:
                    seen.add(k)
                    keys.append(k)
        with Path(path).open("w", encoding="ascii", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=keys, restval="")
            writer.writeheader()
            writer.writerows(self.history)

    def report_md(self, path):
        lines = ["# Thermobox metrics", "", "Snapshots: " + str(len(self.history)), ""]
        if self.history:
            lines += ["| Metric | Latest value |", "| --- | ---: |"]
            lines += ["| " + key + " | " + str(self.history[-1][key]) + " |" for key in METRIC_KEYS if key in self.history[-1]]
            layer_items = [(k, v) for k, v in self.history[-1].items() if k not in METRIC_KEYS]
            if layer_items:
                lines += ["", "## Layer metrics", "", "| Metric | Latest value |", "| --- | ---: |"]
                lines += ["| " + str(k) + " | " + str(v) + " |" for k, v in layer_items]
        Path(path).write_text("\n".join(lines) + "\n", encoding="ascii")


def property_belief_metrics(a, alive, chem, tick):
    """Audit current held/remembered goods, never the whole chemical catalogue.

    All ten L2 properties are scored once per (agent, good). A remembered
    K_PROP replaces its property's prediction in proportion to lazy confidence,
    exactly as in the Sim decider. Normalized absolute error is clipped at one;
    scale is max(1, abs(truth)). The random baseline is the *expected* error
    of uniform [0,1] for bounded properties and [0,2*scale] for energy, using
    deterministic midpoint quadrature (no simulation RNG draws).
    """
    result = dict(belief_accuracy=0.0, belief_error=0.0,
                  belief_accuracy_confidence=0.0, belief_random_error=0.0,
                  belief_l2_accuracy=0.0, belief_kprop_accuracy=0.0,
                  belief_samples=0, belief_kprop_samples=0)
    alive = np.asarray(alive, dtype=np.intp)
    cids, qty = a['inv_cid'][alive], a['inv_qty'][alive]
    rr, ss = np.nonzero((cids >= 0) & (qty > 0))
    mk, ms = a['m_kind'][alive], a['m_subj'][alive]
    valid = ((mk == K_PROP) & (ms >= 0) & (ms < chem.n_compounds)
             & (a['m_stamp'][alive] <= tick) & (a['m_conf'][alive] > 0))
    mr, mt = np.nonzero(valid)
    pairs = np.unique(np.concatenate((np.column_stack((alive[rr], cids[rr, ss])),
                                     np.column_stack((alive[mr], ms[mr, mt])))), axis=0)
    if not len(pairs):
        return result
    ii, cc = pairs[:, 0], pairs[:, 1]
    goods, inverse = np.unique(cc, return_inverse=True)
    truth = np.array([chem.properties(int(c)) for c in goods], dtype=float)[inverse]
    feat = np.array([chem.features(int(c)) for c in goods])[inverse]
    pred = np.einsum('npi,ni->np', a['l2_w'][ii], feat) + a['l2_b'][ii]
    scale = np.maximum(1.0, np.abs(truth))
    score = lambda x: 1 - np.minimum(1, np.abs(x - truth) / scale)
    result['belief_l2_accuracy'] = float(score(pred).mean())
    weights = np.full(pred.shape, 0.1)
    # Bounded 32-slot scan, vectorized over the evaluation corpus.
    strongest = np.zeros(pred.shape)
    observed = np.zeros(pred.shape)
    for slot in range(MEM_SLOTS):
        prop = a['m_val'][ii, slot, 0]
        good = ((a['m_kind'][ii, slot] == K_PROP) & (a['m_subj'][ii, slot] == cc)
                & (prop >= 0) & (prop < PROP_DIM) & (prop == np.floor(prop))
                & (a['m_stamp'][ii, slot] <= tick))
        rows = np.flatnonzero(good)
        pp = prop[rows].astype(int)
        confidence = a['m_conf'][ii[rows], slot] * np.exp(
            -knowledge.DEFAULT_DECAY * np.maximum(0, tick - a['m_stamp'][ii[rows], slot]))
        better = confidence > strongest[rows, pp]
        rows, pp, confidence = rows[better], pp[better], confidence[better]
        strongest[rows, pp] = confidence
        observed[rows, pp] = a['m_val'][ii[rows], slot, 1]
    direct = strongest > 0
    result['belief_kprop_samples'] = int(direct.sum())
    if direct.any():
        result['belief_kprop_accuracy'] = float(score(observed)[direct].mean())
    pred = (1 - strongest) * pred + strongest * observed
    weights = np.maximum(weights, strongest)
    accuracy = score(pred)
    result['belief_accuracy'] = float(accuracy.mean())
    result['belief_error'] = 1 - result['belief_accuracy']
    result['belief_accuracy_confidence'] = float(np.average(accuracy, weights=weights))
    upper = np.ones_like(truth)
    upper[:, P_ENERGY_YIELD] = 2 * scale[:, P_ENERGY_YIELD]
    error = np.zeros_like(truth)
    for k in range(64):
        error += np.minimum(1, np.abs(upper * ((k + .5) / 64) - truth) / scale) / 64
    result['belief_random_error'] = float(error.mean())
    result['belief_samples'] = int(truth.size)
    return result


class ExchangeAudit:
    """Passive provenance and pair counters; never decides or transfers goods.

    Traded receipts are debited first on use/loss/resale (a declared fungible
    attribution convention). Resale means received in an earlier trade, then
    given in another trade, before consumption/reaction/loss. Same-tick resale
    is excluded. Pair proxies count ordinary barter legs, not proven tribute.
    """
    def __init__(self):
        self.receipts = {}
        self.receipt_lots = {}
        self.agent_goods = {}
        self.resales = {}
        self.received = {}
        self.resale_window = []
        self.resale_buckets = {}
        self.seize_pairs = {}
        self.after_seize = {}
        self.seizures = self.successes = self.nonlethal = self.transfers = 0

    def _lots(self, key):
        # Migrate old checkpoints lazily from their single receipt timestamp.
        if not hasattr(self, 'receipt_lots'):
            self.receipt_lots = {}
        if key not in self.receipt_lots:
            amount, tick = self.receipts.get(key, (0, 0))
            self.receipt_lots[key] = [(amount, tick)] if amount > 1e-9 else []
        return self.receipt_lots[key]

    def _sync_receipt(self, key):
        if not hasattr(self, 'agent_goods'):
            self.agent_goods = {}
            for agent, cid in self.receipts:
                self.agent_goods.setdefault(agent, set()).add(cid)
        lots = [(q, t) for q, t in self.receipt_lots[key] if q > 1e-9]
        if lots:
            if key not in self.receipts:
                self.agent_goods.setdefault(key[0], set()).add(key[1])
            self.receipt_lots[key] = lots
            self.receipts[key] = (sum(q for q, _ in lots), lots[-1][1])
        else:
            self.receipts.pop(key, None)
            self.receipt_lots.pop(key, None)
            goods = self.agent_goods.get(key[0])
            if goods is not None:
                goods.discard(key[1])
                if not goods:
                    del self.agent_goods[key[0]]

    def discard(self, agent, cid, qty):
        key = (int(agent), int(cid))
        if key in self.receipts:
            lots = self._lots(key)
            for pos, (amount, tick) in enumerate(lots):
                used = min(amount, max(0.0, qty))
                lots[pos] = (amount - used, tick)
                qty -= used
            self._sync_receipt(key)

    def death(self, agent):
        if not hasattr(self, 'agent_goods'):
            self.agent_goods = {}
            for aa, cid in self.receipts:
                self.agent_goods.setdefault(aa, set()).add(cid)
        # Dense starvation used to scan all traders for every dead agent.
        for cid in self.agent_goods.pop(int(agent), ()):
            key = (int(agent), cid)
            self.receipts.pop(key, None)
            getattr(self, 'receipt_lots', {}).pop(key, None)

    def seize(self, tick, attacker, victim, loot, nonlethal=True, success=False):
        pair = (int(attacker), int(victim))
        count, _ = self.seize_pairs.get(pair, (0, tick))
        self.seize_pairs[pair] = (count + 1, tick)
        self.seizures += 1
        self.successes += int(success)
        self.nonlethal += int(nonlethal)
        for cid, qty in loot.items():
            self.discard(victim, cid, qty)

    def trade(self, trade):
        tick, _, aa, bb, cc, qq, dd, rr = trade
        # Settle outgoing provenance before recording either receipt.
        for agent, cid, qty in ((aa, cc, qq), (bb, dd, rr)):
            key = (int(agent), int(cid))
            # FIFO provenance: a new same-tick top-up must not erase an older
            # eligible receipt, nor turn same-tick churn into money evidence.
            sold = min(sum(q for q, t in self._lots(key) if t < tick), qty)
            if sold > 0:
                self.resales[int(cid)] = self.resales.get(int(cid), 0) + sold
                self.resale_window.append((int(tick), int(cid), float(sold)))
                # Fixed, nonoverlapping intervals make stability independent
                # of how frequently a viewer requests a snapshot.
                if not hasattr(self, 'resale_buckets'):
                    self.resale_buckets = {}
                bucket = self.resale_buckets.setdefault(int(tick) // 256, {})
                bucket[int(cid)] = bucket.get(int(cid), 0) + sold
            self.discard(agent, cid, qty)
            if key not in self.receipts:
                self.receipt_lots.pop(key, None)
        for sender, receiver, cid, qty in ((aa, bb, cc, qq), (bb, aa, dd, rr)):
            key = (int(receiver), int(cid))
            lots = self._lots(key)
            if lots and lots[-1][1] == tick:
                lots[-1] = (lots[-1][0] + float(qty), int(tick))
            else:
                lots.append((float(qty), int(tick)))
            self._sync_receipt(key)
            self.received[int(cid)] = self.received.get(int(cid), 0) + float(qty)
            pair = (int(receiver), int(sender))  # previous attacker, now donor's recipient
            if pair in self.seize_pairs and 0 < tick - self.seize_pairs[pair][1] <= 256:
                self.after_seize[pair] = self.after_seize.get(pair, 0) + 1
                self.transfers += 1

    def reconcile(self, a, rates=None):
        # Spoilage is proportional to traced receipts; all other withdrawals
        # call discard explicitly. Reconciliation also clears dead/reused ids.
        if not self.receipts:
            return
        alive = np.flatnonzero(a['alive'])
        index = dict(zip(a['id'][alive].tolist(), alive.tolist()))
        for key, (amount, tick) in list(self.receipts.items()):
            agent, cid = key
            i = index.get(agent)
            available = 0 if i is None else float(a['inv_qty'][i, a['inv_cid'][i] == cid].sum())
            rate = rates[cid] if rates is not None else 1
            self.receipt_lots[key] = [(q * rate, t) for q, t in self._lots(key)]
            self._sync_receipt(key)
            self.discard(agent, cid, max(0.0, amount * rate - available))

    def snapshot(self, tick, window=256):
        self.resale_window = [r for r in self.resale_window if r[0] > tick - window]
        volumes = {}
        for _, cid, qty in self.resale_window:
            volumes[cid] = volumes.get(cid, 0) + qty
        recent_leader = max(volumes, key=lambda c: (volumes[c], -c)) if volumes else -1
        total = sum(volumes.values())
        # A quiet recent interval used to erase an already observed medium of
        # exchange. Report the cumulative receipt-then-resale leader, alongside
        # the explicitly recent measurements; never substitute barter volume.
        leader = max(self.resales, key=lambda c: (self.resales[c], -c)) if self.resales else -1
        cumulative = sum(self.resales.values())
        leaders = [max(v, key=lambda c: (v[c], -c))
                   for b, v in getattr(self, 'resale_buckets', {}).items()
                   if b < tick // 256 and v]
        return dict(most_traded_share=self.resales.get(leader, 0) / cumulative if cumulative else 0.0,
                    marketable_good_cid=leader, retraded_volume=total,
                    retraded_volume_cumulative=cumulative,
                    marketable_good_recent_cid=recent_leader,
                    most_traded_recent_share=volumes.get(recent_leader, 0) / total if total else 0.0,
                    marketable_good_windows=len(leaders),
                    marketable_good_stability=sum(c == leader for c in leaders) / len(leaders) if leaders else 0.0,
                    marketable_good_retrade_rate=self.resales.get(leader, 0) / max(1e-12, self.received.get(leader, 0)),
                    repeat_seize_pairs=sum(count > 1 for count, _ in self.seize_pairs.values()),
                    transfer_without_force=self.transfers,
                    repeat_transfer_pairs=sum(count > 1 for count in self.after_seize.values()),
                    seizures=self.seizures, successful_seizures=self.successes,
                    nonlethal_seizures=self.nonlethal)


class EmergenceMetrics(Metrics):
    """Sim's extended audit; standalone legacy Metrics contract is preserved."""
    def snapshot(self, tick, a, eco, chem, trades, events):
        trades = list(() if trades is None else trades)
        row = super().snapshot(tick, a, eco, chem, trades, events)
        # Sparse barter cannot support spatial comparisons in a 24-tick slice.
        # Retain volume-weighted realized prices by pair/cell across snapshots.
        # This is historical dispersion, not simultaneous arbitrage evidence.
        if not hasattr(self, '_cell_prices'):
            self._cell_prices = {}
        for trade in trades:
            if isinstance(trade, dict):
                cell = trade['cell']
                c, q, d, r = (trade[k] for k in ('a_cid', 'a_qty', 'b_cid', 'b_qty'))
            else:
                _, cell, _, _, c, q, d, r = trade
            if c == d or min(q, r) <= 0 or not np.isfinite(q + r):
                continue
            if c > d:
                c, q, d, r = d, r, c, q
            totals = self._cell_prices.setdefault((int(c), int(d)), {}).setdefault(int(cell), [0., 0.])
            totals[0] += float(q)
            totals[1] += float(r)
        comparable = [cells for cells in self._cell_prices.values() if len(cells) > 1]
        cvs = []
        for cells in comparable:
            prices = np.array([high / low for low, high in cells.values()])
            cvs.append(float(prices.std() / prices.mean()))
        row['price_cv_cells_recent'] = row['price_cv_cells']
        row['price_cv_cells'] = float(np.mean(cvs)) if cvs else 0.
        row['price_cv_pairs'] = len(comparable)
        row['price_observed_pair_cells'] = sum(len(c) for c in self._cell_prices.values())
        self.history[-1].update(row)
        return row

    def _assembly_max(self, chem):
        return max((chem.assembly_index(c) for c in self._created), default=0)

    def to_csv(self, path):
        seen = set()
        keys = []
        for row in self.history:
            for k in row:
                if k not in seen:
                    seen.add(k)
                    keys.append(k)
        if not keys:
            keys = list(METRIC_KEYS)
        with Path(path).open('w', encoding='ascii', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=keys, restval="")
            writer.writeheader()
            writer.writerows(self.history)

    def report_md(self, path):
        lines = ['# Thermobox metrics', '', 'Snapshots: ' + str(len(self.history)), '',
                 '| Metric | Latest value |', '| --- | ---: |']
        if self.history:
            lines += ['| %s | %s |' % item for item in self.history[-1].items() if item[0] in _BASE_METRIC_KEYS]
            layer_items = [item for item in self.history[-1].items() if item[0] not in _BASE_METRIC_KEYS]
            if layer_items:
                lines += ['', '## Layer metrics', '', '| Metric | Latest value |', '| --- | ---: |']
                lines += ['| %s | %s |' % item for item in layer_items]
        lines += ['', 'price_cv_cells: cumulative volume-weighted realized prices per pair/cell;',
                  'mean CV over pairs observed in >=2 cells. price_cv_pairs is the denominator.',
                  'Zero with no comparable pairs means insufficient spatial observations.',
                  'price_cv_cells_recent uses only the latest snapshot interval.',
                  'Historical cell prices include time effects; this is not a simultaneous quote spread.',
                  'most_traded_share measures received-then-resold units, not all barter volume.',
                  'A high share alone does not demonstrate stable Menger-style money.',
                  'mass_drift in the table is absolute; conservation.mass_drift in the run ledger is relative.',
                  'conservation.mass_drift_absolute exposes the absolute ledger residual.']
        Path(path).write_text('\n'.join(lines) + '\n', encoding='ascii')
