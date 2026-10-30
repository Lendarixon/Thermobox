"""Bitwise differential coverage against the pre-optimization scalar ecology.

The frozen methods below deliberately preserve the original operation order.
No performance threshold: wall-clock timings belong in the benchmark report.
"""
import copy

import numpy as np
import pytest

from thermobox.contracts import P_TOXICITY, WorldConfig
from thermobox.ecology import Ecology
from thermobox.sim import Sim


class _ScalarFormation(Ecology):
    def _retry_overflow(self):
        import numpy as np
        if not self.overflow:
            return
        for key in sorted(self.overflow.keys()):
            cell, cid = key
            qty = float(self.overflow[key])
            if qty <= 0:
                del self.overflow[key]
                continue
            row_c = self.waste_cid[cell]
            row_q = self.waste_qty[cell]
            placed = False
            for s in range(len(row_c)):
                if int(row_c[s]) == cid:
                    row_q[s] = float(row_q[s]) + np.float32(qty)
                    placed = True
                    break
            if not placed:
                for s in range(len(row_c)):
                    if int(row_c[s]) < 0 or float(row_q[s]) <= 0:
                        row_c[s] = cid
                        row_q[s] = np.float32(qty)
                        placed = True
                        break
            if placed:
                del self.overflow[key]

    def _biology_formation(self):
        """Formation-mode biology: same kinetic fluxes, paid atom transforms."""
        import numpy as np
        from thermobox.energy import required_work
        p0 = self.bio[:, 0].astype(np.float64)
        g0 = self.bio[:, 1].astype(np.float64)
        nutrient0 = self.stock[:, self.food_element].astype(np.float64)
        capacity = np.maximum(0.1, 0.8 * self.cap[:, self.food_element])
        growth = 0.16 * p0 * (1 - p0 / capacity) + 0.002 * capacity
        load = np.zeros(self.n_cells)
        for cid in np.unique(self.waste_cid):
            if cid >= 0:
                try:
                    tox = float(self.chem.properties(int(cid))[P_TOXICITY])
                except Exception:
                    tox = 0.0
                load += (np.where(self.waste_cid == cid, self.waste_qty, 0).sum(axis=1)
                         * tox)
        growth = np.minimum(growth, 0.32 * float(self.sunlight) / max(1e-9, 1.0) / (1 + 0.025 * load))
        growth = np.maximum(-p0, np.minimum(growth, nutrient0 / 2))
        eaten = np.minimum(p0 + np.maximum(growth, 0), 0.02 * (p0 + np.maximum(growth, 0)) * g0)
        died = np.minimum(g0, 0.025 * g0)
        H0 = float(self.chem.formation_energy(int(self.bio_cids[0])))
        H1 = float(self.chem.formation_energy(int(self.bio_cids[1])))
        for cell in range(self.n_cells):
            gr = float(growth[cell])
            ea = float(eaten[cell])
            di = float(died[cell])
            dH = H0 * gr + (0.6 * H1 - H0) * 0.0  # predation transfer keeps H
            # net H: growth creates H0*gr; predation moves H0*ea out of plants
            # into 0.6*H1*ea grazers, recycling 0.4*H1-equivalent atoms (H=0);
            # mortality destroys H1*di. Compute exact signed delta below via
            # balance: dH = H0*(gr-ea) + H1*(0.6*ea-di).
            dH = H0 * (gr - ea) + H1 * (0.6 * ea - di)
            # barrier proxy from atom->biomass formation (conservative)
            try:
                fe = int(self.food_element)
                rxn = self.chem._reaction({fe: 2}, [int(self.bio_cids[0])], ())
                barrier = float(rxn.barrier) * max(0.0, gr) / 1.0
            except Exception:
                barrier = 0.0
            need = required_work(dH, barrier if gr > 0 else max(0.0, dH))
            paid = 0.0
            if need > 0:
                paid = self._pay_solar(cell, need)
                if paid < need - 1e-12:
                    s = paid / need if need > 0 else 0.0
                    gr *= s
                    ea *= s
                    di *= s
                    dH = H0 * (gr - ea) + H1 * (0.6 * ea - di)
                else:
                    paid = need
            # commit scaled fluxes
            p1 = p0[cell] + gr - ea
            g1 = g0[cell] + 0.6 * ea - di
            nu = nutrient0[cell] - 2 * gr + 2 * (0.4 * ea + di)
            self.bio[cell, 0] = p1
            self.bio[cell, 1] = g1
            self.stock[cell, self.food_element] = nu
            # outputs (paid work minus stored H) leave as dissipated heat
            self._formation_export += paid - dH

    def _diffuse_formation(self):
        """Formation-mode diffusion: identical transport, but a full row never
        mineralizes for free -- excess goes to the coalescing overflow store."""
        import numpy as np
        if not hasattr(self, '_neighbor_array'):
            self._neighbor_array = np.full((self.n_cells, 4), -1, dtype=np.int32)
            self._degrees = np.array([len(n) for n in self.neighbors], dtype=np.int32)
            for cell, neighbors in enumerate(self.neighbors):
                self._neighbor_array[cell, :len(neighbors)] = neighbors
        self._ensure_atom_counts()
        counts = self._atom_counts
        rate = float(self.diffusion_rate)
        cids = self.waste_cid
        qty = self.waste_qty
        # snapshot incoming per target cell
        incoming = [dict() for _ in range(self.n_cells)]
        for cell in range(self.n_cells):
            degree = int(self._degrees[cell])
            for slot in range(cids.shape[1]):
                cid = int(cids[cell, slot])
                q = float(qty[cell, slot])
                if cid < 0 or q <= 0:
                    continue
                try:
                    n_atoms = int(counts[cid].sum())
                except Exception:
                    n_atoms = 1
                local_rate = rate / np.sqrt(max(1, n_atoms)) if degree else 0.0
                targets = [cell] + [int(self._neighbor_array[cell, e]) for e in range(degree)]
                for e, other in enumerate(targets):
                    amount = q * (1 - local_rate) if e == 0 else q * local_rate / degree
                    if amount <= 0:
                        continue
                    d = incoming[other]
                    d[cid] = d.get(cid, 0.0) + amount
        cids[:] = -1
        qty[:] = 0
        for cell in range(self.n_cells):
            for cid in sorted(incoming[cell].keys()):
                amount = incoming[cell][cid]
                if amount <= 0:
                    continue
                placed = False
                for s in range(cids.shape[1]):
                    if int(cids[cell, s]) == cid:
                        qty[cell, s] = float(qty[cell, s]) + np.float32(amount)
                        placed = True
                        break
                if placed:
                    continue
                for s in range(cids.shape[1]):
                    if int(cids[cell, s]) < 0 or float(qty[cell, s]) <= 0:
                        cids[cell, s] = cid
                        qty[cell, s] = np.float32(amount)
                        placed = True
                        break
                if not placed:
                    key = (cell, int(cid))
                    self.overflow[key] = float(self.overflow.get(key, 0.0)) + float(amount)

    def _react_waste_formation(self, cells=None):
        import numpy as np
        from thermobox.energy import required_work
        seq = range(self.n_cells) if cells is None else cells
        for cell in seq:
            contents = {int(c): float(q) for c, q in zip(
                self.waste_cid[cell], self.waste_qty[cell]) if c >= 0 and q >= 0.05}
            for (cc, c2), q in list(self.overflow.items()):
                if cc == cell:
                    contents[int(c2)] = contents.get(int(c2), 0.0) + float(q)
            dissolved = -1
            contact = getattr(self, 'mineral_contact', 0.0)
            if contact > 0 and self.rng.random() < contact:
                dissolved = int(self.rng.integers(self.n_elements))
                available = min(2.0, float(self.stock[cell, dissolved]))
                if available >= .05:
                    contents[dissolved] = contents.get(dissolved, 0.0) + available
            if not contents:
                continue
            candidates = self.chem.candidate_reactions(sorted(contents), self.rng, join_trials=4)
            for idx in self.rng.permutation(len(candidates)):
                rxn = candidates[int(idx)]
                try:
                    extent = min(1.0, min(contents.get(c, 0) / q for c, q in rxn.consumes.items()))
                except Exception:
                    continue
                if extent <= 0:
                    continue
                dH = (sum(float(self.chem.formation_energy(c)) * q for c, q in rxn.produces.items())
                      - sum(float(self.chem.formation_energy(c)) * q for c, q in rxn.consumes.items()))
                catalyst = next((c for c in rxn.catalysts if c not in rxn.consumes
                                 and contents.get(c, 0) >= .05), None)
                barrier = rxn.barrier * (.5 if catalyst is not None else 1.)
                need = required_work(dH, barrier) * extent
                paid = 0.0
                unit_need = required_work(dH, barrier)
                if need > 0:
                    paid = self._pay_solar(cell, need)
                    if paid < need - 1e-12:
                        extent = paid / unit_need if unit_need > 0 else 0.0
                    else:
                        paid = need
                    if extent <= 1e-6:
                        self._solar_budget[cell] += paid
                        continue
                result = self.chem.react({c: q / extent for c, q in contents.items()}, rxn,
                                         energy_in=unit_need,
                                         catalyst=catalyst)
                if not result.ok:
                    # fund actual barrier if our estimate was short
                    self._solar_budget[cell] += paid
                    continue
                for cid, qty in result.consumed.items():
                    needed = qty * extent
                    slots = np.flatnonzero(self.waste_cid[cell] == cid)
                    if slots.size:
                        slot = int(slots[0])
                        taken = min(needed, float(self.waste_qty[cell, slot]))
                        self.waste_qty[cell, slot] = max(0, float(self.waste_qty[cell, slot]) - taken)
                        needed -= taken
                        if self.waste_qty[cell, slot] <= 0:
                            self.waste_cid[cell, slot] = -1
                    if needed > 1e-12:
                        key = (cell, int(cid))
                        if key in self.overflow:
                            take = min(needed, float(self.overflow[key]))
                            self.overflow[key] = float(self.overflow[key]) - take
                            needed -= take
                            if self.overflow[key] <= 1e-12:
                                del self.overflow[key]
                    if needed > 0:
                        assert cid == dissolved and needed <= float(self.stock[cell, cid]) + 1e-6
                        self.stock[cell, cid] = max(0, float(self.stock[cell, cid]) - needed)
                for cid, qty in result.produced.items():
                    self._store(cell, cid, qty * extent)
                self._formation_export += paid - dH * extent
                break

    def _step_formation(self, tick):
        """Formation step: budget already opened by Sim; never re-registers solar."""
        import numpy as np
        self._regrow()
        self._retry_overflow()
        # weathering with signed dH + shared work rule
        for cid in np.unique(self.waste_cid):
            if cid < 0 or cid < self.n_elements:
                continue
            mask = self.waste_cid == cid
            before_qty = np.where(mask, self.waste_qty, 0).astype(np.float64)
            retention = self.weathering_retention(int(cid))
            retention = np.broadcast_to(np.asarray(retention).reshape(-1, 1), mask.shape)
            target = before_qty * (1.0 - retention)
            H = float(self.chem.formation_energy(int(cid)))
            for cell in range(self.n_cells):
                want = float(target[cell].sum())
                if want <= 1e-12:
                    continue
                # current actual quantity in this cell for this cid
                have = float(before_qty[cell].sum())
                want = min(want, have)
                dH = -H * want  # atoms H=0 minus compound H
                if dH > 0:
                    paid = self._pay_solar(cell, dH)
                    if paid < dH - 1e-12:
                        want = want * (paid / dH) if dH > 0 else 0.0
                        dH = -H * want
                # commit proportionally across slots
                rem = want
                for s in range(mask.shape[1]):
                    if rem <= 0:
                        break
                    if int(self.waste_cid[cell, s]) != int(cid):
                        continue
                    take = min(float(self.waste_qty[cell, s]), rem)
                    self.waste_qty[cell, s] = max(0.0, float(self.waste_qty[cell, s]) - take)
                    rem -= take
                    if self.waste_qty[cell, s] <= 0:
                        self.waste_cid[cell, s] = -1
                done = want - max(0.0, rem)
                if done > 0:
                    counts = np.bincount(self.chem.graph(int(cid))[0], minlength=self.n_elements)
                    self.stock[cell] += (counts * done).astype(np.float32)
                    if -H * done < 0:
                        self._formation_export += -(-H * done) if False else 0.0
                    if dH < 0:
                        self._formation_export += -(dH * (done / want) if want > 0 else 0.0)
        for elem in range(self.n_elements):
            mask = self.waste_cid == elem
            fraction = .02
            recycled = np.where(mask, self.waste_qty * fraction, 0)
            self.waste_qty -= recycled
            self.stock[:, elem] += recycled.sum(axis=1)
        # overflow weathering (same law, intact retry already done)
        for key in sorted(list(self.overflow.keys())):
            cell, cid = key
            qty = float(self.overflow[key])
            if cid < self.n_elements or qty <= 0:
                continue
            ret = float(np.asarray(self.weathering_retention(int(cid))).reshape(-1)[0] if False else self.weathering_retention(int(cid)))
            # scalar retention (no temperature field)
            lost = qty * (1.0 - ret)
            if lost <= 1e-12:
                continue
            H = float(self.chem.formation_energy(int(cid)))
            dH = -H * lost
            if dH > 0:
                paid = self._pay_solar(cell, dH)
                if paid < dH - 1e-12:
                    lost = lost * (paid / dH) if dH > 0 else 0.0
            if lost <= 0:
                continue
            self.overflow[key] = qty - lost
            if self.overflow[key] <= 1e-12:
                del self.overflow[key]
            counts = np.bincount(self.chem.graph(int(cid))[0], minlength=self.n_elements)
            self.stock[cell] += (counts * lost).astype(np.float32)
        self._biology()
        self._diffuse()
        # NOTE: no energy_in_total increment and no _reaction_budget here;
        # Sim owns the single solar budget in formation mode.
        self._react_waste(range(tick % self.reaction_stride, self.n_cells, self.reaction_stride))


def _sim(width=8, height=7, seed=1):
    return Sim(WorldConfig(seed=seed, width=width, height=height, n_agents=20,
                           max_agents=200, decider="energy", chem_elements="real",
                           chem_canonical="fast", n_elements=9),
               thermodynamics="formation")


def _reference(eco):
    ref = copy.deepcopy(eco)
    ref.__class__ = _ScalarFormation
    return ref


def _assert_ecology(actual, expected):
    for name in ("stock", "bio", "waste_cid", "waste_qty"):
        a, b = getattr(actual, name), getattr(expected, name)
        assert a.dtype == b.dtype
        assert a.tobytes() == b.tobytes(), name
    assert list(actual.overflow.items()) == list(expected.overflow.items())
    for name in ("_formation_export", "influx_total", "energy_in_total"):
        assert float(getattr(actual, name)).hex() == float(getattr(expected, name)).hex(), name
    if actual._solar_budget is None:
        assert expected._solar_budget is None
    else:
        assert actual._solar_budget.tobytes() == expected._solar_budget.tobytes()
    assert actual.rng.bit_generator.state == expected.rng.bit_generator.state


@pytest.mark.parametrize("width,height", [(1, 1), (1, 5), (2, 3), (5, 4)])
@pytest.mark.parametrize("rate", [0.0, 0.12, 1.0])
def test_diffusion_bitwise_scalar_reference(width, height, rate):
    eco = _sim(width, height).eco
    rng = np.random.default_rng(123)
    eco.diffusion_rate = rate
    eco.waste_cid[:] = rng.integers(-1, eco.chem.n_compounds, eco.waste_cid.shape)
    # Include duplicate cids, subnormals, rounding boundaries and full rows.
    eco.waste_qty[:] = np.exp2(rng.uniform(-149, 20, eco.waste_qty.shape))
    for cell in range(eco.n_cells):
        for cid in range(eco.chem.n_compounds):
            eco.overflow[cell, cid] = float(rng.random())
    ref = _reference(eco)
    for _ in range(3):
        eco._diffuse_formation()
        ref._diffuse_formation()
        _assert_ecology(eco, ref)
        eco._retry_overflow()
        ref._retry_overflow()
        _assert_ecology(eco, ref)


@pytest.mark.parametrize("budget", [None, 0.0, 1e-8, 4.0])
def test_biology_bitwise_scalar_reference(budget):
    eco = _sim().eco
    rng = np.random.default_rng(42)
    eco.bio[:] = rng.uniform(0, 200, eco.bio.shape)
    eco.stock[:] = rng.uniform(0, 20, eco.stock.shape)
    eco.waste_cid[:] = rng.integers(-1, eco.chem.n_compounds, eco.waste_cid.shape)
    eco.waste_qty[:] = rng.uniform(0, 20, eco.waste_qty.shape)
    if budget is not None:
        eco._solar_budget = np.full(eco.n_cells, budget)
    ref = _reference(eco)
    for _ in range(3):
        eco._biology_formation()
        ref._biology_formation()
        _assert_ecology(eco, ref)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_formation_sim_bitwise_scalar_reference(seed):
    sim = _sim(seed=seed)
    ref = _sim(seed=seed)
    # Both signs of formation energy, full rows and abundant overflow, in
    # deliberate insertion order. Limited sunlight exercises partial payment.
    for eco in (sim.eco, ref.eco):
        rng = np.random.default_rng(123)
        for elem in range(eco.n_elements):
            eco.chem.intern((elem, elem), ((0, 1, 1),))
        eco.waste_cid[:] = rng.integers(0, eco.chem.n_compounds, eco.waste_cid.shape)
        eco.waste_qty[:] = rng.uniform(0.01, 30, eco.waste_qty.shape)
        for cell in reversed(range(eco.n_cells)):
            for cid in reversed(range(eco.chem.n_compounds)):
                eco.overflow[cell, cid] = float(rng.uniform(0.01, 5))
        eco.sunlight = 0.001
    ref.eco.__class__ = _ScalarFormation
    for _ in range(40):
        sim.step()
        ref.step()
        _assert_ecology(sim.eco, ref.eco)
        for name in sim.a:
            assert sim.a[name].tobytes() == ref.a[name].tobytes(), name
        assert (sim.births, sim.deaths, sim.trades_total) == (ref.births, ref.deaths, ref.trades_total)


def test_reactions_repeated_cells_keep_overflow_order():
    eco = _sim(2, 2).eco
    eco.open_solar_budget()
    for cell in reversed(range(eco.n_cells)):
        for cid in reversed(range(eco.chem.n_compounds)):
            eco.overflow[cell, cid] = 0.25
    ref = _reference(eco)
    cells = [3, 0, 3, 1, 0, 2, 3]
    eco._react_waste_formation(cells)
    ref._react_waste_formation(cells)
    _assert_ecology(eco, ref)
