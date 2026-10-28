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
            assembly_max=max((chem.assembly_index(c) for c in range(chem.n_compounds)), default=0),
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
        with Path(path).open("w", encoding="ascii", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=METRIC_KEYS)
            writer.writeheader()
            writer.writerows(self.history)

    def report_md(self, path):
        lines = ["# Thermobox metrics", "", "Snapshots: " + str(len(self.history)), ""]
        if self.history:
            lines += ["| Metric | Latest value |", "| --- | ---: |"]
            lines += ["| " + key + " | " + str(self.history[-1][key]) + " |" for key in METRIC_KEYS]
        Path(path).write_text("\n".join(lines) + "\n", encoding="ascii")
