"""MatterPool layer: the world as parcels of real compounds, with fire.

Owner requirement: "soil" is a convention. The planet is stored as actual
constituent matter: huge lumps of interned compounds. An agent can split off
a small piece (take) and interact with it; lumps nobody touches stay as big
lumps (no per-gram objects). Optimisation by merging: lumps with the same cid
in one cell are one slot (lazy coalescing); when the fixed table is full, the
lowest mass x stability lump is moved into a neighbouring cell holding the
same cid, or -- if no neighbour holds it -- dissolved into ecology.stock
(its actual atoms), conserving mass. No cross-cid merging (it would invent a
compound). Agent trash, corpses (via the shared waste store) and
spoiled food enter the same table through Arrhenius-rate absorption.

Ecology bridge (minimal, additive only): ecology.stock is the bioavailable
fraction, released ONLY by weathering/dissolution of lumps via the existing
shared law Ecology.weathering_retention (Arrhenius in T_cell). Mass is never
created. ecology.py is untouched.

Fire is emergent, no recipe: an ambient atmosphere is modelled as an
infinite-reservoir oxidiser compound (a ready combination, never free atoms).
Cells hotter than both the ignition floor and a candidate reaction's barrier
burn lump fuel + atmospheric oxidiser via chem.react at T_cell. Reaction heat
raises T_cell; ash stays as lumps; gases leave to the atmosphere. Atmospheric
mass entering/leaving is tracked per element (atm_atoms) and counted in
mass_total(), so the sim ledger stays closed. Heat diffuses to neighbours and
is lost toward ambient; agents in hot cells take health damage.

Agent affordance (no scripts): heat(cell, energy) pays energy to raise T_cell
(friction/spark); take/put move pieces through the same belief-and-surprise
learning pattern as world_soil (noisy memory beliefs, K_CLASS benefit learned
from experienced outcomes). Nothing hard-codes "make fire".

Attach with enable_pool(sim); default OFF, WorldConfig unchanged.
"""

from __future__ import annotations

import numpy as np

from .contracts import (
    PROP_DIM,
    P_STABILITY,
    P_ENERGY_YIELD,
    P_NUTRITION,
    P_DENSITY,
    K_PROP,
    K_CLASS,
    K_PLACE,
    G_CARRY,
    A_STORE,
    A_REST,
    A_REACT,
    A_EXPLORE,
    A_INVEST,
)
from .layers import Layer
from . import inventory as inv, knowledge
from .physics.thermo import arrhenius, K_B

#: ambient reference temperature (reduced units, same convention as physics)
T_AMBIENT = 1.0


class PoolLayer(Layer):
    name = "pool"

    def __init__(self, sim, K=8, ignition_T=1.6, tolerable_T=2.0,
                 heat_cap=6.0, cooling_rate=0.05, diffusion_rate=0.10,
                 exploration=0.03, heat_cost=3.0, burn_cap=2.0,
                 ox_per_tick=3.0, exchange_fire=False, honest_sensing=False,
                 heat_capacity="constant", kinetics="threshold"):
        """heat_capacity: 'constant' (default, legacy behaviour bit-identical)
        or 'composition' (formation mode only): per-cell C_c = 3*K_B*N_c
        (Dulong-Petit) where N_c counts pool-lump atoms + the cell's share of
        eco matter (stock/biomass/waste/overflow) + atmosphere share. In
        legacy mode 'composition' behaves exactly as 'constant'.
        kinetics: 'threshold' (default, today's fire path) or 'unified'
        (K3a heat part only: every lump slot carries its own heat U_lump;
        requires formation thermodynamics and heat_capacity='composition').
        Fire still uses the existing burn path for now (K3b replaces it)."""
        super().__init__(sim)
        if int(K) < 2:
            raise ValueError("K must be >= 2")
        if heat_capacity not in ("constant", "composition"):
            raise ValueError("heat_capacity must be 'constant' or 'composition'")
        if kinetics not in ("threshold", "unified"):
            raise ValueError("kinetics must be 'threshold' or 'unified'")
        for v in (ignition_T, tolerable_T, heat_cap, heat_cost, burn_cap,
                  ox_per_tick):
            if not np.isfinite(v) or v <= 0:
                raise ValueError("pool parameters must be finite and positive")
        if not 0 <= exploration <= 1 or not 0 <= cooling_rate <= 1 \
                or not 0 <= diffusion_rate <= 1:
            raise ValueError("invalid pool rate parameters")
        self.K = int(K)
        self.ignition_T = float(ignition_T)
        self.tolerable_T = float(tolerable_T)
        self.heat_cap = float(heat_cap)
        self.cooling_rate = float(cooling_rate)
        self.diffusion_rate = float(diffusion_rate)
        self.exploration = float(exploration)
        self.heat_cost = float(heat_cost)
        self.burn_cap = float(burn_cap)
        self.ox_per_tick = float(ox_per_tick)
        self.exchange_fire = bool(exchange_fire)
        self.honest_sensing = bool(honest_sensing)
        self.heat_capacity_mode = str(heat_capacity)
        self.formation = (getattr(sim, "thermodynamics", "legacy") == "formation")
        if kinetics == "unified" and not (
                bool(self.formation)
                and str(heat_capacity) == "composition"):
            raise ValueError(
                "kinetics='unified' requires formation thermodynamics "
                "and heat_capacity='composition'")
        self.kinetics_mode = str(kinetics)
        self.U_lump = None  # (C, K) per-lump heat, unified mode only
        self._C = None  # per-cell heat capacity cache (composition mode)
        self._evict_move = None  # stash for eviction U-transfer (composition)
        self.sensor_rng = np.random.default_rng(int(sim.cfg.seed) + 100003)
        self.censored = 0
        self.ambiguous = 0
        self.C = int(sim.cfg.width * sim.cfg.height)
        self.pool_cid = np.full((self.C, self.K), -1, dtype=np.int32)
        self.pool_qty = np.zeros((self.C, self.K), dtype=np.float32)
        self.T_cell = np.full(self.C, T_AMBIENT, dtype=np.float64)
        self._atm_atoms = np.zeros(sim.cfg.n_elements, dtype=np.float64)
        self._seeded = False
        self.ox_cid = -1
        self.fire_rxns = {}          # fuel cid -> Reaction (exothermic, uses ox)
        self.fire_events = 0
        self._ignited = set()
        self.burned_mass = 0.0
        self.merged_mass = 0.0
        self.mineralized_mass = 0.0
        self.heats = 0
        self.ignitions = 0
        self.takes = 0
        self.puts = 0
        # Round 2 diagnosis counters (all int unless noted).
        self.heats_no_fuel = 0     # heat() paid in a cell with no known fuel
        self.fire_no_fuel = 0      # hot-cell burn attempt, no known fuel
        self.fire_no_oxidiser = 0  # applicable fuel but a co-reactant missing
        self.fire_below_barrier = 0  # fuel present but T too low / draw missed
        self.evictions = 0         # full-table evictions
        self.evicted_mass = 0.0    # lump mass displaced by evictions
        self.last_evicted_cid = -1
        self.last_evicted_qty = 0.0
        self.trash_seen = 0
        self.learning_updates = 0
        self._burned_mark = np.zeros(self.C, dtype=np.float64)
        self.pending = {}            # (agent id, cell) -> heat record
        self.expired = 0
        self.credit_horizon = 192
        self.rng = np.random.default_rng(int(sim.cfg.seed) + 99991)
        self._atom_cache = {}
        self._heat_probe_cache = None
        self._searched = set()  # cids already probed for fire reactions
        self.U = np.full(self.C, float(heat_cap) * T_AMBIENT, dtype=np.float64)
        self._atm_H = 0.0
        self._exported_heat = 0.0
        self._bath_exchange = 0.0
        self._boundary_input = 0.0
        self.fire_lists = {}

    def _composition_active(self):
        """True only in formation mode with heat_capacity='composition'.
        Legacy mode always uses the constant heat_cap (bit-identical)."""
        return (bool(getattr(self, "formation", False))
                and getattr(self, "heat_capacity_mode", "constant") == "composition")

    def _unified_active(self):
        """True only for kinetics='unified' (K3a lump heat). Threshold mode
        executes the exact historical code paths."""
        return (str(getattr(self, "kinetics_mode", "threshold")) == "unified"
                and self._composition_active())

    def _ensure_U_lump(self):
        """Allocate the (C, K) per-lump heat table if missing or misshaped."""
        ul = getattr(self, "U_lump", None)
        if ul is None or not isinstance(ul, np.ndarray) \
                or ul.shape != (self.C, self.K):
            self.U_lump = np.zeros((self.C, self.K), dtype=np.float64)
        return self.U_lump

    def _qty(self, q):
        """Quantity scalar: float64 in unified mode (conservation to 1e-9),
        float32 in threshold mode (bit-identical legacy behaviour)."""
        if self._unified_active():
            return float(q)
        return np.float32(q)

    def _lump_C(self):
        """Per-slot heat capacity (C, K): 3*K_B*atoms(cid)*qty (Dulong-Petit,
        same law as H1). Empty slots have C = 0."""
        C = np.zeros((self.C, self.K), dtype=np.float64)
        for cid in np.unique(self.pool_cid):
            cid = int(cid)
            if cid < 0:
                continue
            m = (self.pool_cid == cid)
            if not np.any(m):
                continue
            try:
                nat = float(np.sum(self._counts(cid)))
            except Exception:
                nat = 0.0
            if nat <= 0:
                continue
            C[m] = 3.0 * float(K_B) * nat * np.asarray(
                self.pool_qty, dtype=np.float64)[m]
        return C

    def lump_T(self, cell=None):
        """Per-lump temperature U_lump/C_lump (0 on empty slots). With a cell
        index, returns that cell's K-vector."""
        self._ensure_U_lump()
        C = self._lump_C()
        T = np.zeros((self.C, self.K), dtype=np.float64)
        np.divide(np.asarray(self.U_lump, dtype=np.float64), C, out=T,
                  where=C > 0)
        if cell is None:
            return T
        return T[int(cell)]

    def _lump_exchange(self):
        """K3a tick exchange lump <-> cell before edge diffusion/cooling:
        Q = diffusion_rate * C_l*C_c/(C_l+C_c) * (T_l - T_c) per lump slot.
        Internal transfer: U_lump + U conserved exactly."""
        self._ensure_U_lump()
        self._refresh_C()
        Cc = np.asarray(self._C, dtype=np.float64)
        U = np.asarray(self.U, dtype=np.float64)
        Cl = self._lump_C()
        rate = float(self.diffusion_rate)
        for cell in range(self.C):
            cc = float(Cc[cell])
            if not np.isfinite(cc) or cc <= 0:
                continue
            for s in range(self.K):
                cl = float(Cl[cell, s])
                if not cl > 0:
                    continue
                Tl = float(self.U_lump[cell, s]) / cl
                Tc = float(U[cell]) / cc
                if Tl == Tc:
                    continue
                Q = rate * (cl * cc / (cl + cc)) * (Tl - Tc)
                self.U_lump[cell, s] = float(self.U_lump[cell, s]) - Q
                U[cell] = float(U[cell]) + Q
            self.T_cell[cell] = float(U[cell]) / cc
        self.U = U

    def _cell_C(self):
        """Per-cell heat capacity array.

        Constant mode: uniform heat_cap (legacy behaviour, exact).
        Composition mode (formation only): C_c = 3*K_B*N_c (Dulong-Petit),
        N_c = pool-lump atoms + the cell's eco matter (stock atoms, biomass
        molecules x atoms, waste molecules x atoms, overflow molecules x
        atoms) + atmosphere share _atm_atoms.sum()/n_cells. No floor
        constant; the atmosphere share keeps N_c > 0 and C_c > 0 is asserted.
        Unified kinetics mode: the cell's C counts only non-lump matter
        (lump heat lives in U_lump with its own C_lump).
        """
        if not self._composition_active():
            return np.full(self.C, float(self.heat_cap), dtype=np.float64)
        if self._unified_active():
            C = self._cell_C_nonlump()
            assert np.all(C > 0), "composition heat capacity must be positive"
            return C
        eco = self.sim.eco
        n = np.zeros(self.C, dtype=np.float64)
        for cid in np.unique(self.pool_cid):
            cid = int(cid)
            if cid < 0:
                continue
            m = (self.pool_cid == cid)
            q = np.where(m, self.pool_qty.astype(np.float64), 0.0).sum(axis=1)
            n += q * float(np.sum(self._counts(cid)))
        try:
            n += np.asarray(eco.stock, dtype=np.float64).sum(axis=1)
        except Exception:
            pass
        try:
            bio = np.asarray(eco.bio, dtype=np.float64)
            for k in range(min(2, bio.shape[1])):
                n += bio[:, k] * float(np.sum(self._counts(int(eco.bio_cids[k]))))
        except Exception:
            pass
        try:
            wc = np.asarray(eco.waste_cid)
            wq = np.asarray(eco.waste_qty, dtype=np.float64)
            for cid in np.unique(wc):
                cid = int(cid)
                if cid < 0:
                    continue
                n += np.where(wc == cid, wq, 0.0).sum(axis=1) * float(np.sum(self._counts(cid)))
        except Exception:
            pass
        try:
            for (cell, cid), qty in dict(getattr(eco, "overflow", {})).items():
                n[int(cell)] += float(qty) * float(np.sum(self._counts(int(cid))))
        except Exception:
            pass
        try:
            n += float(np.asarray(self._atm_atoms, dtype=np.float64).sum()) / max(1, self.C)
        except Exception:
            pass
        C = 3.0 * float(K_B) * n
        assert np.all(C > 0), "composition heat capacity must be positive"
        return C

    def _cell_C_nonlump(self):
        """Non-lump part of the composition capacity (unified kinetics):
        eco matter + atmosphere share only, times 3*K_B. Lump atoms are
        excluded: their heat lives in U_lump."""
        eco = self.sim.eco
        n = np.zeros(self.C, dtype=np.float64)
        try:
            n += np.asarray(eco.stock, dtype=np.float64).sum(axis=1)
        except Exception:
            pass
        try:
            bio = np.asarray(eco.bio, dtype=np.float64)
            for k in range(min(2, bio.shape[1])):
                n += bio[:, k] * float(np.sum(self._counts(int(eco.bio_cids[k]))))
        except Exception:
            pass
        try:
            wc = np.asarray(eco.waste_cid)
            wq = np.asarray(eco.waste_qty, dtype=np.float64)
            for cid in np.unique(wc):
                cid = int(cid)
                if cid < 0:
                    continue
                n += np.where(wc == cid, wq, 0.0).sum(axis=1) * float(np.sum(self._counts(cid)))
        except Exception:
            pass
        try:
            for (cell, cid), qty in dict(getattr(eco, "overflow", {})).items():
                n[int(cell)] += float(qty) * float(np.sum(self._counts(int(cid))))
        except Exception:
            pass
        try:
            n += float(np.asarray(self._atm_atoms, dtype=np.float64).sum()) / max(1, self.C)
        except Exception:
            pass
        return 3.0 * float(K_B) * n

    def _refresh_C(self):
        """Recompute the per-cell heat capacity cache and re-derive T from U.

        Called once per tick plus after every pool-visible matter transfer
        (take/put/scavenge/weathering/burn). Stale between refreshes when
        matter moves through channels the pool cannot see (eco harvest,
        agent eat/consume, emissions, death drops, regrow/diffuse/biology);
        U itself stays exact, only T_cell derived from a stale C is briefly
        off. In constant mode this is just the legacy T sync.
        """
        if not self._composition_active():
            self._sync_T_from_U()
            return
        self._C = self._cell_C()
        self.T_cell = np.asarray(self.U, dtype=np.float64) / self._C

    def heat_total(self):
        """Sensible heat held by the pool: cell U plus per-lump U (unified kinetics)."""
        total = float(np.asarray(self.U, dtype=np.float64).sum())
        if self.U_lump is not None:
            total += float(np.asarray(self.U_lump, dtype=np.float64).sum())
        return total

    def _sync_T_from_U(self):
        if self._composition_active():
            if self._C is None or len(np.asarray(self._C)) != self.C:
                self._C = self._cell_C()
            self.T_cell = np.asarray(self.U, dtype=np.float64) / self._C
            return
        self.T_cell = np.asarray(self.U, dtype=np.float64) / float(self.heat_cap)

    def _sync_U_from_T(self):
        if self._composition_active():
            if self._C is None or len(np.asarray(self._C)) != self.C:
                self._C = self._cell_C()
            self.U = np.asarray(self.T_cell, dtype=np.float64) * self._C
            return
        self.U = np.asarray(self.T_cell, dtype=np.float64) * float(self.heat_cap)

    def set_temperature_for_test(self, cell, T):
        """Explicit boundary-work injection helper for formation-mode tests."""
        cell = int(cell)
        T = float(T)
        if not self.formation:
            self.T_cell[cell] = T
            return 0.0
        self._refresh_C()
        if self._composition_active():
            C = np.asarray(self._C, dtype=np.float64)
        else:
            C = np.full(self.C, float(self.heat_cap), dtype=np.float64)
        old_U = float(self.U[cell])
        new_U = float(C[cell]) * T
        dU = new_U - old_U
        self.U[cell] = new_U
        self._refresh_C()
        self._boundary_input += dU
        try:
            self.sim._energy_boundary += dU
        except Exception:
            pass
        return dU

    def pool_H_total(self):
        total = 0.0
        for cid in np.unique(self.pool_cid):
            if cid >= 0:
                try:
                    H = float(self.sim.chem.formation_energy(int(cid)))
                except Exception:
                    continue
                total += H * float(self.pool_qty[self.pool_cid == cid].sum(dtype=np.float64))
        return float(total)

    # --- setup ------------------------------------------------------
    def on_init(self):
        if getattr(self, "formation", False):
            self._sync_T_from_U()
        expected = int(self.sim.cfg.width * self.sim.cfg.height)
        if self.pool_cid.shape[0] != expected:
            self.C = expected
            self.pool_cid = np.full((self.C, self.K), -1, dtype=np.int32)
            self.pool_qty = np.zeros((self.C, self.K), dtype=np.float32)
            self.T_cell = np.full(self.C, T_AMBIENT, dtype=np.float64)
            self.U = np.full(self.C, float(self.heat_cap) * T_AMBIENT, dtype=np.float64)
            self._burned_mark = np.zeros(self.C, dtype=np.float64)
            self.U_lump = None
            self._seeded = False
        if not self._seeded:
            self._seed_planet()
            self._find_fire_reactions()
            self._seeded = True
        if self._composition_active():
            # Start at ambient temperature with composition capacity so the
            # seeded planet carries no spurious sensible heat.
            self._refresh_C()
            self.U = np.asarray(self._C, dtype=np.float64) * T_AMBIENT
            self._sync_T_from_U()
        if self._unified_active():
            # Unified kinetics keeps quantities in float64 (conservation to
            # 1e-9); threshold stays float32 (bit-identical legacy).
            try:
                self.pool_qty = np.asarray(self.pool_qty, dtype=np.float64)
            except Exception:
                pass
            # Every lump slot starts at the ambient temperature of the matter
            # it was seeded from. Only zero-heat occupied slots are filled,
            # so a re-init never destroys tracked heat.
            self._ensure_U_lump()
            Cl = self._lump_C()
            need = (self.pool_cid >= 0) & (self.pool_qty > 0) \
                & (np.asarray(self.U_lump) == 0.0) & (Cl > 0)
            self.U_lump[need] = Cl[need] * T_AMBIENT

    def _seed_planet(self):
        """Seed each cell with a few lumps of interned COMPOUNDS (minerals /
        rock built from the element table), never free atoms. Choice follows
        element rarity, deterministic from seed."""
        chem, eco = self.sim.chem, self.sim.eco
        r = np.random.default_rng(int(self.sim.cfg.seed) + 777)
        rarity = np.asarray(chem.elem_rarity, dtype=np.float64)
        p = rarity / rarity.sum()
        E = chem.n_elements
        # ambient oxidiser: ready combination (dimer of commonest element)
        ox_e = int(np.argmax(rarity))
        self.ox_cid = chem.intern((ox_e, ox_e), ((0, 1, 1),))
        val = chem.elem_valence
        for cell in range(self.C):
            n = 2 + int(r.random() < 0.5)
            for _ in range(n):
                e1 = int(r.choice(E, p=p))
                e2 = int(r.choice(E, p=p))
                try:
                    if r.random() < 0.3 and val[e1] >= 2 and val[e2] >= 1:
                        cid = chem.intern((e1, e2, e1),
                                          ((0, 1, 1), (1, 2, 1)))
                    else:
                        cid = chem.intern((e1, e2), ((0, 1, 1),))
                except ValueError:
                    cid = chem.intern((e1, e1), ((0, 1, 1),))
                assert cid >= E, "seeded matter must be compounds, not atoms"
                qty = float(8.0 + 24.0 * r.random())
                self._raw_put(cell, cid, qty)

    def _raw_put(self, cell, cid, qty):
        """Direct insert used only at seeding time (table known to be empty)."""
        for s in range(self.K):
            if self.pool_cid[cell, s] == cid:
                self.pool_qty[cell, s] += self._qty(qty)
                return
        for s in range(self.K):
            if self.pool_cid[cell, s] < 0:
                self.pool_cid[cell, s] = cid
                self.pool_qty[cell, s] = self._qty(qty)
                return

    def _keep_fire_rxn(self, rxn):
        """Keep a reaction as a fire route only if it consumes ox + a non-ox
        compound, dH<0 and dG<-0.05. Stores the single most negative route
        per fuel cid (default behaviour preserved)."""
        chem = self.sim.chem
        if self.ox_cid not in rxn.consumes or rxn.dG >= -0.05:
            return
        dh = (sum(chem.formation_energy(c) * q for c, q in rxn.produces.items())
              - sum(chem.formation_energy(c) * q for c, q in rxn.consumes.items()))
        if not dh < 0:
            return
        fuels = [c for c in rxn.consumes if c != self.ox_cid
                 and c >= chem.n_elements]
        if not fuels:
            return
        for f in fuels:
            if getattr(self, "formation", False):
                lst = self.fire_lists.setdefault(int(f), [])
                key = (tuple(sorted(rxn.consumes.items())),
                       tuple(sorted(rxn.produces.items())))
                if all((tuple(sorted(r.consumes.items())), tuple(sorted(r.produces.items()))) != key
                       for r in lst):
                    lst.append(rxn)
            if f not in self.fire_rxns or rxn.dG < self.fire_rxns[f].dG:
                self.fire_rxns[f] = rxn

    def _find_fire_reactions(self, trials=1200):
        """Discover exothermic fuel+oxidiser reactions among seeded lumps.

        Uses a private Generator so the sim RNG stream is untouched. No
        recipe is hard-coded: whatever candidate_reactions yields that is
        exothermic and consumes a lump plus the oxidiser qualifies.
        Round 2: wider search (more trials, higher cap) plus a refresh path
        (_probe_fire_cid) so trash compounds arriving later are probed too.
        Seeded cids are marked searched at the end."""
        chem = self.sim.chem
        search_rng = np.random.default_rng(int(self.sim.cfg.seed) + 31337)
        cids = sorted({int(c) for c in np.unique(self.pool_cid) if c >= 0}
                      | {int(self.ox_cid)})
        for _ in range(trials):
            try:
                cands = chem.candidate_reactions(cids, search_rng)
            except Exception:
                continue
            for rxn in cands:
                if self.ox_cid not in rxn.consumes or rxn.dG >= -0.05:
                    continue
                fuels = [c for c in rxn.consumes if c != self.ox_cid
                         and c in cids and c >= chem.n_elements]
                if not fuels:
                    continue
                for f in fuels:
                    if f not in self.fire_rxns or \
                            rxn.dG < self.fire_rxns[f].dG:
                        self.fire_rxns[f] = rxn
            if len(self.fire_rxns) >= 16:
                break
        if self.exchange_fire:
            for f in sorted(c for c in cids
                            if c >= chem.n_elements and c != int(self.ox_cid)):
                try:
                    xcands = chem.exchange_reactions(f, int(self.ox_cid))
                except Exception:
                    continue
                for rxn in xcands:
                    self._keep_fire_rxn(rxn)
        if getattr(self, "formation", False):
            for f in sorted(c for c in cids
                            if c >= chem.n_elements and c != int(self.ox_cid)):
                try:
                    routes = chem.contact_routes(f, int(self.ox_cid))
                except Exception:
                    continue
                for rxn in routes:
                    self._keep_fire_rxn(rxn)
        self._searched |= set(cids)

    def _probe_fire_cid(self, cid, trials=24):
        """Probe one newly seen compound for an exothermic oxidiser reaction.
        Same filter as the initial search; best (lowest dG) reaction wins."""
        chem = self.sim.chem
        cid = int(cid)
        if cid < chem.n_elements or cid == int(self.ox_cid):
            self._searched.add(cid)
            return
        self._searched.add(cid)
        cids = [cid, int(self.ox_cid)]
        for _ in range(trials):
            try:
                cands = chem.candidate_reactions(cids, self.rng)
            except Exception:
                continue
            for rxn in cands:
                if self.ox_cid not in rxn.consumes or rxn.dG >= -0.05:
                    continue
                if cid not in rxn.consumes:
                    continue
                if cid not in self.fire_rxns or \
                        rxn.dG < self.fire_rxns[cid].dG:
                    self.fire_rxns[cid] = rxn
        if self.exchange_fire:
            try:
                xcands = chem.exchange_reactions(cid, int(self.ox_cid))
            except Exception:
                xcands = []
            for rxn in xcands:
                if cid not in rxn.consumes:
                    continue
                self._keep_fire_rxn(rxn)
        if getattr(self, "formation", False):
            try:
                routes = chem.contact_routes(cid, int(self.ox_cid))
            except Exception:
                routes = []
            for rxn in routes:
                if cid not in rxn.consumes:
                    continue
                self._keep_fire_rxn(rxn)

    def _refresh_fire_search(self, budget=6):
        """Probe unseen compounds sitting in currently hot cells, bounded per
        tick so the search cannot dominate step cost. Fixes round-1 cause:
        trash cids arriving after init were never searchable as fuel."""
        hot = self._hot_cells()
        if len(hot) == 0:
            return
        try:
            n_elements = self.sim.chem.n_elements
        except Exception:
            return
        cands = sorted({int(c) for c in np.unique(self.pool_cid[hot])
                        if c >= n_elements and c != int(self.ox_cid)
                        and c not in self._searched})
        for cid in cands[:max(0, int(budget))]:
            self._probe_fire_cid(cid)

    # --- atom bookkeeping --------------------------------------------
    def _counts(self, cid):
        cid = int(cid)
        hit = self._atom_cache.get(cid)
        if hit is None:
            hit = np.bincount(self.sim.chem.graph(cid)[0],
                              minlength=self.sim.cfg.n_elements)
            if len(self._atom_cache) > 4096:
                self._atom_cache.clear()
            self._atom_cache[cid] = hit
        return hit

    # --- split / merge -------------------------------------------------
    def take(self, cell, cid, qty):
        """Split up to qty off the cell's lump of cid. Never more than
        exists, never teleport (cell-local only). Returns qty taken.

        Composition mode: the removed matter carries its sensible heat
        3*K_B*n_moved*T_cell out of U, booked to the exterior bath balance
        (_bath_exchange / _exported_heat) so the formation energy ledger
        still closes; T_cell is then unchanged by the removal.

        Unified kinetics mode: the lump's own heat leaves with it (split at
        the parent lump's T) and is booked to the exterior balance exactly
        like the composition path above; the cell's U is untouched."""
        if not self._composition_active():
            return self._take_raw(cell, cid, qty)
        if self._unified_active():
            cell, cid = int(cell), int(cid)
            self._ensure_U_lump()
            self._refresh_C()
            got = self._take_raw(cell, cid, qty)
            self._refresh_C()
            return got
        cell, cid = int(cell), int(cid)
        self._refresh_C()
        T = float(np.asarray(self.U, dtype=np.float64)[cell]
                  / np.asarray(self._C, dtype=np.float64)[cell])
        got = self._take_raw(cell, cid, qty)
        if got > 0:
            moved = float(got) * float(np.sum(self._counts(cid)))
            Q = 3.0 * float(K_B) * moved * T
            self.U[cell] -= Q
            self._bath_exchange += Q
            if Q > 0:
                self._exported_heat += Q
            self._refresh_C()
        return got

    def _take_raw(self, cell, cid, qty, _book=True):
        """Original take body without heat bookkeeping (internal use).

        Unified mode: the removed fraction of the slot's heat leaves with
        the matter (same T as the parent lump). With _book=True it is booked
        to the exterior bath balance exactly like the H1 take path; with
        _book=False (burn consumption) the heat is removed from the slot
        without exterior booking and the caller re-routes it. Threshold mode
        behaviour is unchanged."""
        cell, cid, qty = int(cell), int(cid), float(qty)
        if not 0 <= cell < self.C or qty <= 0:
            return 0.0
        for s in range(self.K):
            if self.pool_cid[cell, s] == cid:
                cur = float(self.pool_qty[cell, s])
                got = min(qty, cur)
                rem = cur - got
                if rem <= 1e-9:
                    self.pool_qty[cell, s] = 0.0
                    self.pool_cid[cell, s] = -1
                else:
                    self.pool_qty[cell, s] = self._qty(rem)
                if self._unified_active() and got > 0:
                    self._ensure_U_lump()
                    Q = self._lump_split_heat(cell, s, got, cur)
                    if _book:
                        self._bath_exchange += Q
                        if Q > 0:
                            self._exported_heat += Q
                return got
        return 0.0

    def _lump_split_heat(self, cell, s, got, cur):
        """Remove the got/cur fraction of slot (cell, s) heat (split keeps
        the parent's T). Returns the removed heat Q; the slot keeps the rest.
        Unified mode only; caller must have ensured U_lump."""
        if got <= 0 or cur <= 0:
            return 0.0
        f = min(1.0, float(got) / float(cur))
        Q = f * float(self.U_lump[int(cell), int(s)])
        if float(cur) - float(got) <= 1e-9:
            self.U_lump[int(cell), int(s)] = 0.0
        else:
            self.U_lump[int(cell), int(s)] = float(
                self.U_lump[int(cell), int(s)]) - Q
        return float(Q)

    def _lump_endow(self, cell, s, qty_added):
        """New lump matter starts at the cell temperature; its heat
        C_added*T_cell is taken from the cell (ledger-neutral). Merge adds
        to the slot's existing heat. Unified mode only."""
        cell, s = int(cell), int(s)
        qty_added = float(qty_added)
        if qty_added <= 0:
            return 0.0
        cid = int(self.pool_cid[cell, s])
        if cid < 0:
            return 0.0
        try:
            nat = float(np.sum(self._counts(cid)))
        except Exception:
            nat = 0.0
        if nat <= 0:
            return 0.0
        Tcell = float(self.T_cell[cell])
        Q = 3.0 * float(K_B) * nat * qty_added * Tcell
        self.U[cell] = float(self.U[cell]) - Q
        self.U_lump[cell, s] = float(self.U_lump[cell, s]) + Q
        try:
            cc = float(np.asarray(self._C, dtype=np.float64)[cell])
        except Exception:
            cc = float(self._cell_C()[cell])
        if cc > 0:
            self.T_cell[cell] = float(self.U[cell]) / cc
        return float(Q)

    def _unified_consume(self, cell, cid, qty):
        """Unified burn consumption: reduce the slot qty like _take_raw and
        return (got, Q), where Q is the removed heat WITHOUT exterior
        booking (the matter stays in the cell system, so the caller re-routes
        Q into products / the fuel lump). Unified mode only."""
        self._ensure_U_lump()
        cell, cid = int(cell), int(cid)
        for s in range(self.K):
            if self.pool_cid[cell, s] == cid:
                cur = float(self.pool_qty[cell, s])
                got = min(float(qty), cur)
                rem = cur - got
                if rem <= 1e-9:
                    self.pool_qty[cell, s] = 0.0
                    self.pool_cid[cell, s] = -1
                else:
                    self.pool_qty[cell, s] = self._qty(rem)
                Q = self._lump_split_heat(cell, s, got, cur)
                return got, Q
        return 0.0, 0.0

    def _evict_score(self, cid, qty):
        """Eviction score: lump mass x stability. Lowest is evicted first.
        The +0.05 floor keeps zero-stability lumps comparable by mass
        instead of always losing to any stable lump. Cross-cid merging is
        deliberately NOT done here: folding two different cids into one slot
        would invent a compound, so cid identity is kept and the victim is
        either moved (same cid elsewhere) or mineralised to its atoms."""
        try:
            mass = float(self.sim.chem.mass(int(cid))) * float(qty)
        except Exception:
            mass = float(qty)
        try:
            stab = max(0.0, float(
                self.sim.chem.properties(int(cid))[P_STABILITY]))
        except Exception:
            stab = 0.0
        return mass * (stab + 0.05)

    def put(self, cell, cid, qty):
        """Merge qty of cid into the cell's lump table (lazy coalescing).
        When slots are full, evict the lowest mass x stability lump: move it
        into a neighbouring cell holding the same cid, else dissolve it into
        ecology.stock (its actual atoms). Mass is conserved; moved/dissolved
        mass reported in metrics together with the eviction report. Cross-cid
        merging is refused (it would invent a compound). Returns qty merged.

        Composition mode: incoming matter arrives under the ambient-free
        assumption (it carries no sensible heat into U, so T_cell drops as C
        grows); a victim lump moved to a neighbour carries its sensible heat
        with it (U transfer, ledger-neutral). A victim mineralised into
        eco.stock stays in the same cell, so C and T are unchanged.

        Unified kinetics mode: incoming matter starts at the cell temperature
        with its heat taken from the cell (ledger-neutral); merge adds heats.
        A victim moved to a neighbour carries its lump heat with it; a
        victim mineralised into eco.stock returns its heat to the cell.
        """
        if not self._composition_active():
            return self._put_raw(cell, cid, qty)
        if self._unified_active():
            self._ensure_U_lump()
            self._evict_move = None
            got = self._put_raw(cell, cid, qty)
            self._evict_move = None
            self._refresh_C()
            return got
        cell, cid = int(cell), int(cid)
        self._refresh_C()
        Tsrc = float(np.asarray(self.U, dtype=np.float64)[cell]
                     / np.asarray(self._C, dtype=np.float64)[cell])
        self._evict_move = None
        got = self._put_raw(cell, cid, qty)
        mv = self._evict_move
        self._evict_move = None
        if mv is not None:
            src, dst, nat = mv
            Q = 3.0 * float(K_B) * float(nat) * Tsrc
            self.U[int(src)] -= Q
            self.U[int(dst)] += Q
        self._refresh_C()
        return got

    def _put_raw(self, cell, cid, qty):
        """Original put body without heat-capacity bookkeeping.

        Unified mode: incoming matter is endowed at the cell temperature
        (heat taken from the cell, merge adds); a moved victim's lump heat
        travels to the neighbour slot, a mineralised victim's heat returns
        to the cell. Threshold mode behaviour is unchanged."""
        cell, cid, qty = int(cell), int(cid), float(qty)
        if not 0 <= cell < self.C or qty <= 0:
            return 0.0
        unified = self._unified_active()
        if unified:
            self._ensure_U_lump()
        for s in range(self.K):
            if self.pool_cid[cell, s] == cid:
                self.pool_qty[cell, s] += self._qty(qty)
                if unified:
                    self._lump_endow(cell, s, qty)
                return qty
        for s in range(self.K):
            if self.pool_cid[cell, s] < 0 or self.pool_qty[cell, s] <= 0:
                self.pool_cid[cell, s] = cid
                self.pool_qty[cell, s] = self._qty(qty)
                if unified:
                    # reclaim any residual heat of the recycled slot to the
                    # cell, then endow the new lump at the cell temperature.
                    self.U[cell] = float(self.U[cell]) + float(
                        self.U_lump[cell, s])
                    self.U_lump[cell, s] = 0.0
                    self._lump_endow(cell, s, qty)
                return qty
        # table full: evict the lowest mass x stability lump
        scores = np.full(self.K, np.inf)
        for s in range(self.K):
            c = int(self.pool_cid[cell, s])
            if c >= 0:
                scores[s] = self._evict_score(c,
                                              float(self.pool_qty[cell, s]))
        victim = int(np.argmin(scores))
        vcid = int(self.pool_cid[cell, victim])
        vqty = float(self.pool_qty[cell, victim])
        vmass = vqty * self.sim.chem.mass(vcid)
        vheat = float(self.U_lump[cell, victim]) if unified else 0.0
        moved = False
        for nb in self.sim.eco.neighbors[cell]:
            for s in range(self.K):
                if self.pool_cid[nb, s] == vcid:
                    self.pool_qty[nb, s] += self._qty(vqty)
                    if unified:
                        # the moved lump carries its heat with it.
                        self.U_lump[nb, s] = float(self.U_lump[nb, s]) + vheat
                    moved = True
                    break
            if moved:
                if self._composition_active():
                    try:
                        nat = float(vqty) * float(np.sum(self._counts(vcid)))
                    except Exception:
                        nat = 0.0
                    self._evict_move = (int(cell), int(nb), nat)
                break
        if not moved:
            if getattr(self, "formation", False):
                # Paid atomization: endothermic dissolution needs solar work.
                # Without funds the original compound is kept via eco overflow.
                from .energy import required_work
                H = float(self.sim.chem.formation_energy(int(vcid)))
                dH = -H * float(vqty)
                paid = 0.0
                try:
                    paid = self.sim.eco._pay_solar(int(cell), max(0.0, dH))
                except Exception:
                    paid = 0.0
                if dH > 0 and paid < dH - 1e-12:
                    # defer: keep victim in place, stash incoming into overflow
                    if self._unified_active():
                        # refund the partial solar draw: no work was done, so
                        # the budget must stay intact (else paid energy would
                        # vanish from the ledger).
                        try:
                            if getattr(self.sim.eco, "_solar_budget", None) is not None:
                                self.sim.eco._solar_budget[int(cell)] = float(
                                    self.sim.eco._solar_budget[int(cell)]) + float(paid)
                        except Exception:
                            pass
                    key = (int(cell), int(cid))
                    self.sim.eco.overflow[key] = float(self.sim.eco.overflow.get(key, 0.0)) + float(qty)
                    return 0.0
                if dH < 0:
                    try:
                        self.sim.eco._formation_export += -dH
                    except Exception:
                        pass
            counts = self._counts(vcid)
            self.sim.eco.stock[cell] += (counts * vqty).astype(np.float32)
            self.mineralized_mass += vmass
            if unified:
                # dissolved victim stays in the cell: its heat moves to it.
                self.U[cell] = float(self.U[cell]) + vheat
        self.merged_mass += vmass
        self.evictions += 1
        self.evicted_mass += vmass
        self.last_evicted_cid = vcid
        self.last_evicted_qty = vqty
        self.pool_cid[cell, victim] = cid
        self.pool_qty[cell, victim] = self._qty(qty)
        if unified:
            # victim heat already re-routed above; endow the newcomer.
            self.U_lump[cell, victim] = 0.0
            self._lump_endow(cell, victim, qty)
        return qty

    def _scavenge(self):
        """Absorb waste-store matter into lumps at the shared physical decay
        rate: per cell, fraction (1 - retention) of each waste compound moves
        this tick, with retention = Ecology.weathering_retention(cid, T_cell)
        (Arrhenius in T, stability-dependent). Mass-conserving: removed waste
        reappears as lumps via put() (same-cid coalescing or scored
        eviction). Replaces the round-1 strided scavenger whose fixed
        1.0-per-slot inflow fragmented every table to K small trash lumps."""
        sim = self.sim
        wc = sim.eco.waste_cid
        wq = sim.eco.waste_qty
        for cid in np.unique(wc):
            cid = int(cid)
            if cid < 0:
                continue
            m = (wc == cid) & (wq > 0)
            if not np.any(m):
                continue
            qcell = np.where(m, wq, 0.0).sum(axis=1)
            has = np.flatnonzero(qcell > 0)
            if len(has) == 0:
                continue
            try:
                ret = np.asarray(
                    sim.eco.weathering_retention(cid, self.T_cell[has]),
                    dtype=np.float64)
            except Exception:
                ret = np.asarray(sim.eco.weathering_retention(cid),
                                 dtype=np.float64)
            ret = np.broadcast_to(ret, qcell[has].shape).astype(np.float64)
            move = qcell[has] * (1.0 - ret)
            ncol = wc.shape[1]
            for cell, mv in zip(has, move):
                mv = float(mv)
                if not np.isfinite(mv) or mv <= 1e-9:
                    continue
                mv = min(mv, float(qcell[cell]))
                # Dust floor: a compound not already tabled here must arrive
                # with at least 0.05 molecules to claim a new slot (same dust
                # floor the waste store historically used). Without this,
                # every trace compound fragments the table into K dust slots
                # and eviction churns forever; the mass stays in waste,
                # still conserved. Coalescing into an existing slot is
                # always allowed (no new slot is consumed).
                if mv < 0.05 and not np.any(self.pool_cid[cell] == cid):
                    continue
                rem = mv
                for s in range(ncol):
                    if rem <= 0:
                        break
                    if int(wc[cell, s]) != cid:
                        continue
                    take = min(float(wq[cell, s]), rem)
                    wq[cell, s] = float(wq[cell, s]) - take
                    rem -= take
                    if wq[cell, s] <= 0:
                        wc[cell, s] = -1
                        wq[cell, s] = 0.0
                if mv - rem > 0:
                    self._put_raw(int(cell), cid, mv - rem)
        if self._composition_active():
            self._refresh_C()

    def lump_stability(self, cid):
        """Compound stability for durable-structure reads (buildings are
        lumps with durable structure; see POOL_NOTES.md)."""
        try:
            return float(self.sim.chem.properties(int(cid))[P_STABILITY])
        except Exception:
            return 0.0

    # --- agent affordances ----------------------------------------------
    def _decider_is_energy(self):
        """True when turn-level pool decisions come from decide_energy
        candidates (task C3): the private _afford rules must not run."""
        return getattr(self.sim.cfg, "decider", "legacy") == "energy"

    def _deposit_to_lump(self, cell, paid, cid=None):
        """Unified heat deposit: paid energy goes into one lump slot of the
        cell (the cid slot when given and present, else the lump with the
        largest C). With no lumps present it falls back to the cell U.
        Returns the slot index, or -1 for the cell fallback."""
        cell = int(cell)
        self._ensure_U_lump()
        Cl = self._lump_C()
        best = -1
        if cid is not None:
            for s in range(self.K):
                if int(self.pool_cid[cell, s]) == int(cid) \
                        and float(self.pool_qty[cell, s]) > 0:
                    best = s
                    break
        if best < 0:
            row = [(float(Cl[cell, s]), s) for s in range(self.K)
                   if int(self.pool_cid[cell, s]) >= 0
                   and float(self.pool_qty[cell, s]) > 0]
            if row:
                row.sort()
                best = int(row[-1][1])
        if best < 0:
            self.U[cell] = float(self.U[cell]) + float(paid)
            self._sync_T_from_U()
            return -1
        self.U_lump[cell, best] = float(self.U_lump[cell, best]) + float(paid)
        return int(best)

    def heat(self, i, energy, cid=None):
        """Agent friction/spark: pay personal energy, raise current cell T.

        Unified kinetics mode: the paid heat is deposited into one lump
        (the cid lump when given, else the lump with the largest C in the
        cell) instead of the cell body."""
        if getattr(self, "honest_sensing", False):
            sim, a = self.sim, self.sim.a
            i = int(i)
            try:
                obs = self.observe_local(i)
            except Exception:
                return 0.0
            if not obs.get("detected"):
                return 0.0
            bb = [(float(self._benefit(i, int(c))), int(c)) for c, _ in obs["detected"]]
            bb.sort(reverse=True)
            target = int(bb[0][1]) if bb else int(obs["detected"][0][0])
            return float(self._honest_pay_heat(i, float(energy), obs, target))
        sim, a = self.sim, self.sim.a
        i = int(i)
        energy = float(energy)
        if not np.isfinite(energy) or energy <= 0 or not a["alive"][i]:
            return 0.0
        if float(a["energy"][i]) < energy:
            return 0.0
        cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
        if getattr(self, "formation", False):
            before = float(a["energy"][i])
            a["energy"][i] = np.float32(max(0.0, before - energy))
            paid = before - float(a["energy"][i])
            if self._unified_active():
                self._deposit_to_lump(int(cell), paid, cid)
            else:
                self.U[int(cell)] += paid
                self._sync_T_from_U()
            self.heats += 1
            if self._unified_active():
                # No fire-route table in unified mode: heat counts as fuelled
                # whenever the cell holds any lump matter.
                if not bool(np.any((self.pool_cid[int(cell)] >= 0)
                                    & (self.pool_qty[int(cell)] > 0))):
                    self.heats_no_fuel += 1
            elif not self._is_fuel_cell(cell):
                self.heats_no_fuel += 1
            aid = int(a["id"][i])
            if (aid, cell) not in self.pending:
                self.pending[aid, cell] = dict(tick=sim.tick,
                                               burned=self._burned_mark[cell],
                                               expected=0.0)
            return paid
        paid = sim._pay(i, energy)
        self.T_cell[cell] += paid / self.heat_cap
        self.heats += 1
        # Diagnose at heat time: was there any known fuel in this cell?
        # Agents heat from believed value, so paid heat often lands where no
        # applicable fuel/reaction exists (round-1 seed-2 pattern).
        if not self._is_fuel_cell(cell):
            self.heats_no_fuel += 1
        aid = int(a["id"][i])
        if (aid, cell) not in self.pending:
            self.pending[aid, cell] = dict(tick=sim.tick,
                                           burned=self._burned_mark[cell],
                                           expected=0.0)
        return paid

    def agent_take(self, i, cid, qty):
        """Agent splits a piece off its current cell's lump into inventory."""
        sim, a = self.sim, self.sim.a
        i = int(i)
        cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
        got = self.take(cell, cid, qty)
        if got <= 0:
            return 0.0
        stored = inv.add(a, i, int(cid), got)
        if stored < got:  # inventory full: remainder stays in the lump
            self.put(cell, int(cid), got - stored)
        if stored > 0:
            self.takes += 1
        return stored

    def agent_put(self, i, cid, qty):
        """Agent drops carried matter into its current cell's lump table."""
        sim, a = self.sim, self.sim.a
        i = int(i)
        removed = inv.remove(a, i, int(cid), float(qty))
        if removed <= 0:
            return 0.0
        cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
        sim.exchange_audit.discard(int(a["id"][i]), int(cid), removed)
        got = self.put(cell, int(cid), removed)
        if got > 0:
            self.puts += 1
        return got

    # --- energy-decider candidates (task C3) -------------------------------
    def action_candidates(self, i):
        """Report physically possible pool moves for agent row i (no scoring).

        take: one candidate per lump slot holding matter, qty capped at the
          8.0 handling batch (and at free carry room); the layer charges no
          transport work, so cost is 0.0. put: one candidate per carried
          cargo slot, qty capped at the 2.0 drop batch, cost 0.0. heat: one
          candidate for the agent's cell when lumps are present, the cell is
          below ignition and the agent can pay; cost is the TRUE paid amount
          heat()/ _honest_pay_heat() charges (heat_cost). Valuation happens
          in decide_energy from beliefs only; execute_candidate performs the
          move. In energy-decider mode the private _afford rules never run.
        """
        sim, a = self.sim, self.sim.a
        i = int(i)
        if not bool(a["alive"][i]):
            return []
        out = []
        w = int(sim.cfg.width)
        cell = int(a["y"][i]) * w + int(a["x"][i])
        try:
            import thermobox.genetics as _gen
            room = float(_gen.trait(a["genome"][i], G_CARRY)
                         - float(a["inv_qty"][i].sum()))
        except Exception:
            room = 0.0
        for s in range(self.K):
            cid = int(self.pool_cid[cell, s])
            qty = float(self.pool_qty[cell, s])
            if cid < 0 or not qty > 0:
                continue
            qtake = min(qty, 8.0, max(0.0, room))
            if qtake > 0.01:
                key = ("pool_take", int(cid), float(qtake))
                out.append((key, dict(kind="take", cid=int(cid),
                                      qty=float(qtake), cost=0.0,
                                      cell=int(cell))))
        try:
            cargo = inv.contents(a, i)
        except Exception:
            cargo = {}
        for cid, qty in cargo.items():
            if not float(qty) > 0.01:
                continue
            qput = min(float(qty), 2.0)
            key = ("pool_put", int(cid), float(qput))
            out.append((key, dict(kind="put", cid=int(cid),
                                  qty=float(qput), cost=0.0,
                                  cell=int(cell))))
        lumps = bool(np.any((self.pool_cid[cell] >= 0)
                             & (self.pool_qty[cell] > 0)))
        try:
            T = float(self.T_cell[cell])
        except Exception:
            T = float("inf")
        if self._unified_active():
            if lumps and T < float(self.tolerable_T) \
                    and float(a["energy"][i]) >= float(self.heat_cost):
                key = ("pool_heat", int(cell))
                out.append((key, dict(kind="heat", cid=-1,
                                       qty=float(self.heat_cost),
                                       cost=float(self.heat_cost),
                                       cell=int(cell))))
        elif lumps and T < float(self.ignition_T) \
                and float(a["energy"][i]) >= float(self.heat_cost):
            key = ("pool_heat", int(cell))
            out.append((key, dict(kind="heat", cid=-1,
                                   qty=float(self.heat_cost),
                                   cost=float(self.heat_cost),
                                   cell=int(cell))))
        return out

    def execute_candidate(self, i, key):
        """Perform a candidate from action_candidates; the agent's turn is
        spent on it (decide_energy returns A_IDLE for the row so resolution
        does nothing else). Returns the layer's measured result."""
        sim, a = self.sim, self.sim.a
        i = int(i)
        kind = str(key[0])
        if kind == "pool_take":
            return self.agent_take(i, int(key[1]), float(key[2]))
        if kind == "pool_put":
            return self.agent_put(i, int(key[1]), float(key[2]))
        if kind == "pool_heat":
            return self.heat(i, float(self.heat_cost))
        raise ValueError("unknown pool candidate %r" % (key,))

    def believed_properties(self, i, cid):
        """Noisy personal belief: L2 prediction + K_PROP memory, never truth."""
        sim, a = self.sim, self.sim.a
        cid = int(cid)
        props = knowledge.l2_predict(a, i, sim.chem.features(cid)).astype(
            np.float64)
        slots = knowledge._matching(a, i, K_PROP, cid)
        for slot in slots:
            prop = int(a["m_val"][i, slot, 0])
            if 0 <= prop < len(props):
                conf = float(knowledge._effective(a, i, np.array([slot]),
                                                  sim.tick)[0])
                props[prop] = ((1 - conf) * props[prop]
                               + conf * float(a["m_val"][i, slot, 1]))
        noise = sim.rng.normal(0.0, 0.05, size=len(props))
        return np.maximum(0.0, props + noise)

    def _benefit(self, i, cid):
        found, value, conf = knowledge.mem_read(self.sim.a, i, K_CLASS,
                                                -100000 - cid, self.sim.tick)
        return float(value[1]) * conf if found else 0.0

    def _learn(self, i, cid, observed_gain, qty):
        sim, a = self.sim, self.sim.a
        prior = self._benefit(i, cid)
        target = np.clip(observed_gain / max(0.01, qty), -32, 32)
        surprise = abs(observed_gain)
        rate = 0.12 + 0.25 * float(a["genome"][i, 4]) / 255.0
        rate *= 0.5 + surprise / (1 + surprise)
        estimate = prior + min(0.8, rate) * (target - prior)
        attn = 0.5 + 0.5 * float(a["genome"][i, 2]) / 255.0
        knowledge.mem_write(a, i, K_CLASS, -100000 - cid,
                            (A_STORE, estimate, 0), 0.8 * attn, sim.tick,
                            src=int(a["id"][i]))
        self.learning_updates += 1

    # --- honest sensing (step 5, opt-in) ---------------------------------
    def observe_local(self, i):
        """Sole pool-material/T input for honest heat decisions.

        No truth access: never touches dG, fire_rxns, _is_fuel_cell, burn
        marks or operational yield. Canonical cid order; independent sensor
        RNG (seed+100003). Returns dict(cell, T_measured, detected).
        """
        sim, a = self.sim, self.sim.a
        i = int(i)
        w = int(sim.cfg.width)
        cell = int(a["y"][i]) * w + int(a["x"][i])
        qty_by_cid = {}
        for s in range(self.K):
            cid = int(self.pool_cid[cell, s])
            q = float(self.pool_qty[cell, s])
            if cid >= 0 and q > 0:
                qty_by_cid[cid] = qty_by_cid.get(cid, 0.0) + q
        try:
            _ov = getattr(self.sim.eco, "overflow", {})
            for (ocell, ocid), oq in list(_ov.items()):
                if int(ocell) == int(cell) and float(oq) > 0:
                    qty_by_cid[int(ocid)] = qty_by_cid.get(int(ocid), 0.0) + float(oq)
        except Exception:
            pass
        items = sorted(qty_by_cid.items())
        if len(items) > self.K:
            top = sorted(items, key=lambda kv: (-kv[1], kv[0]))[:self.K]
            items = sorted(top)
        if getattr(self, "formation", False):
            try:
                if self._composition_active():
                    self._refresh_C()
                    Ttrue = float(np.asarray(self.U, dtype=np.float64)[cell]
                                  / np.asarray(self._C, dtype=np.float64)[cell])
                else:
                    Ttrue = float(np.asarray(self.U, dtype=np.float64)[cell]
                                  / float(self.heat_cap))
            except Exception:
                Ttrue = float(self.T_cell[cell])
        else:
            Ttrue = float(self.T_cell[cell])
        Tmeas = float(Ttrue + float(self.sensor_rng.normal(0.0, 0.02)))
        detected = []
        for cid, qty in items:
            pdet = 1.0 - float(np.exp(-qty / 0.5))
            if float(self.sensor_rng.random()) < pdet:
                mq = float(qty * float(self.sensor_rng.lognormal(
                    mean=-0.5 * 0.15 ** 2, sigma=0.15)))
                if np.isfinite(mq) and mq > 0:
                    detected.append((int(cid), float(mq)))
        return dict(cell=int(cell), T_measured=float(Tmeas),
                    detected=list(detected))

    def _cell_degree(self, cell):
        w = int(self.sim.cfg.width)
        h = int(self.sim.cfg.height)
        x = int(cell) % w
        y = int(cell) // w
        d = 0
        if x > 0:
            d += 1
        if x + 1 < w:
            d += 1
        if y > 0:
            d += 1
        if y + 1 < h:
            d += 1
        return int(d)

    def _honest_predict_T(self, rec, current_tick):
        Tamb = float(T_AMBIENT)
        diff = float(self.diffusion_rate)
        cool = float(self.cooling_rate)
        deg = int(rec.get("degree", self._cell_degree(int(rec.get("cell", 0)))))
        if getattr(self, "formation", False):
            f = (1.0 - diff * 0.5 * deg) * (1.0 - cool)
        else:
            f = (1.0 - diff) * (1.0 - cool)
        T = float(rec["T0"])
        paid = dict(rec.get("paid_by_tick", {}))
        t0 = int(rec["tick"])
        try:
            if self._composition_active() and self._C is not None:
                _Ccap = float(np.asarray(self._C, dtype=np.float64)[int(rec.get("cell", 0))])
            else:
                _Ccap = float(self.heat_cap)
        except Exception:
            _Ccap = float(self.heat_cap)
        if t0 in paid:
            T += float(paid[t0]) / _Ccap
        for t in range(t0 + 1, int(current_tick)):
            T = Tamb + (T - Tamb) * f
            if t in paid:
                T += float(paid[t]) / _Ccap
        # decay from last transport to now (current measurement is
        # post-transport, pre-heat of current tick)
        if int(current_tick) > t0:
            pass
        return float(T)

    def _honest_pay_heat(self, i, energy, obs, target):
        sim, a = self.sim, self.sim.a
        i = int(i)
        energy = float(energy)
        if not np.isfinite(energy) or energy <= 0 or not a["alive"][i]:
            return 0.0
        if float(a["energy"][i]) < energy:
            return 0.0
        cell = int(obs.get("cell", int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])))
        if getattr(self, "formation", False):
            before = float(a["energy"][i])
            a["energy"][i] = np.float32(max(0.0, before - energy))
            paid = before - float(a["energy"][i])
            if self._unified_active():
                self._deposit_to_lump(int(cell), paid, int(target))
            else:
                self.U[int(cell)] += paid
                self._sync_T_from_U()
        else:
            paid = sim._pay(i, energy)
            self.T_cell[cell] += paid / self.heat_cap
        self.heats += 1
        try:
            if self._unified_active():
                if not bool(np.any((self.pool_cid[int(cell)] >= 0)
                                    & (self.pool_qty[int(cell)] > 0))):
                    self.heats_no_fuel += 1
            elif not self._is_fuel_cell(cell):
                self.heats_no_fuel += 1
        except Exception:
            pass
        aid = int(a["id"][i])
        key = (aid, int(cell))
        q0 = {int(c): float(q) for c, q in obs.get("detected", [])}
        if key not in self.pending:
            self.pending[key] = dict(target=int(target), q0=dict(q0),
                                      T0=float(obs.get("T_measured", 1.0)),
                                      paid=float(paid),
                                      paid_by_tick={int(sim.tick): float(paid)},
                                      tick=int(sim.tick), cell=int(cell),
                                      degree=int(self._cell_degree(int(cell))),
                                      cids0=sorted(q0.keys()))
        else:
            rec = self.pending[key]
            rec["paid"] = float(rec.get("paid", 0.0)) + float(paid)
            try:
                rec["paid_by_tick"][int(sim.tick)] = float(
                    rec["paid_by_tick"].get(int(sim.tick), 0.0)) + float(paid)
            except Exception:
                rec["paid_by_tick"] = {int(sim.tick): float(paid)}
        return float(paid)

    def _honest_credit(self, alive):
        sim, a = self.sim, self.sim.a
        by_id = {int(a["id"][i]): int(i) for i in alive}
        cur_cell = {}
        for i in alive:
            cur_cell[int(a["id"][i])] = int(a["y"][int(i)]) * int(sim.cfg.width) + int(a["x"][int(i)])
        thresh_T = 3.0 * float(np.sqrt(0.02 ** 2 + 0.10 ** 2))
        for key, rec in sorted(list(self.pending.items())):
            aid, cell0 = int(key[0]), int(key[1])
            if aid not in by_id:
                del self.pending[key]
                continue
            i = int(by_id[aid])
            if int(cur_cell.get(aid, -1)) != int(cell0):
                self.censored += 1
                del self.pending[key]
                continue
            if int(sim.tick) - int(rec.get("tick", 0)) > int(self.credit_horizon):
                self.expired += 1
                del self.pending[key]
                continue
            # need at least one tick of cooling/transport before judging
            if int(sim.tick) <= int(rec.get("tick", 0)):
                continue
            obs = self.observe_local(i)
            Tpred = self._honest_predict_T(rec, int(sim.tick))
            resid = float(obs["T_measured"]) - float(Tpred)
            if not resid > thresh_T:
                continue
            cur = {int(c): float(q) for c, q in obs.get("detected", [])}
            target = int(rec.get("target", -1))
            q0map = dict(rec.get("q0", {}))
            cids0 = list(rec.get("cids0", sorted(q0map.keys())))
            if target not in cur or target not in q0map:
                self.ambiguous += 1
                del self.pending[key]
                continue
            q0t = float(q0map[target])
            if not q0t > 0:
                self.ambiguous += 1
                del self.pending[key]
                continue
            loss_t = q0t - float(cur[target])
            pass_t = loss_t > 3.0 * 0.15 * q0t
            if not pass_t:
                self.ambiguous += 1
                del self.pending[key]
                continue
            multi = False
            for cid in cids0:
                if int(cid) == int(target):
                    continue
                q0o = float(q0map.get(int(cid), 0.0))
                if not q0o > 0:
                    continue
                qo = float(cur.get(int(cid), 0.0))
                # vanished other cid: cannot prove it did not burn -> ambiguous
                if int(cid) not in cur:
                    multi = True
                    break
                if (q0o - qo) > 3.0 * 0.15 * q0o:
                    multi = True
                    break
            if multi:
                self.ambiguous += 1
                del self.pending[key]
                continue
            qty_loss = float(loss_t)
            if not qty_loss > 1e-9:
                self.ambiguous += 1
                del self.pending[key]
                continue
            gain = 6.0 * float(resid)
            t = float(np.clip(gain / max(0.01, qty_loss), 0.0, 32.0))
            # route through existing surprise/rate machinery (positive only)
            self._learn(int(i), int(target), float(t * max(0.01, qty_loss)), float(qty_loss))
            # _learn clips to [-32,32]; our target already in [0,32]
            del self.pending[key]

    def _run_afford(self, alive):
        """Call-site gate (task C3): in energy-decider mode the private rule
        is never invoked (so a monkeypatched raiser stays silent); credit /
        burn / physics bookkeeping around it is untouched."""
        if self._decider_is_energy():
            return
        self._afford(alive)

    def _run_afford_honest(self, alive):
        """Honest-sensing variant of the call-site gate (task C3)."""
        if self._decider_is_energy():
            return
        self._afford_honest(alive)

    def _afford_honest(self, alive):
        # Task C3: in energy-decider mode the turn-level decisions come from
        # decide_energy pool candidates; the private rule never runs. Physics,
        # burn, credit and learning bookkeeping below/around it are untouched.
        if self._decider_is_energy():
            return
        import math as _math
        sim, a = self.sim, self.sim.a
        elig = alive[((sim.tick + a["id"][alive]) % sim.decide_period == 0)
                      & ~a["is_player"][alive]
                      & np.isin(a["last_action"][alive],
                                (A_STORE, A_INVEST, A_REST, A_REACT,
                                 A_EXPLORE))]
        for i in elig:
            i = int(i)
            cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
            for s in range(self.K):
                cid = int(self.pool_cid[cell, s])
                qty = float(self.pool_qty[cell, s])
                if cid < 0 or qty <= 0:
                    continue
                b = self.believed_properties(i, cid)
                val = (float(b[P_ENERGY_YIELD]) * 2.0
                       + float(b[P_NUTRITION])) * min(qty, 8.0)
                cost = (0.25 * float(np.log1p(min(qty, 8.0)
                                              * float(b[P_DENSITY]))) + 0.4)
                if val > cost and float(a["energy"][i]) > 45:
                    self.agent_take(i, cid, min(qty, 8.0))
                    cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
                    break
            cargo = inv.contents(a, i)
            for cid, qty in cargo.items():
                if qty <= 0.01:
                    continue
                b = self.believed_properties(i, cid)
                keep = qty * (float(b[P_ENERGY_YIELD])
                              + 0.25 * float(b[P_NUTRITION]))
                if keep < 0.5 and a["last_action"][i] in (A_STORE, A_REST):
                    self.agent_put(i, cid, min(qty, 2.0))
                    break
            obs = self.observe_local(i)
            cell = int(obs.get("cell", cell))
            detected = list(obs.get("detected", []))
            Tmeas = float(obs.get("T_measured", 1.0))
            if not detected:
                continue
            if not Tmeas < float(self.tolerable_T):
                continue
            if float(a["energy"][i]) <= 55 * sim.cfg.base_metab:
                continue
            if float(sim.rng.random()) < float(self.exploration):
                idx = int(sim.rng.integers(len(detected)))
                target = int(detected[idx][0])
                if float(sim.rng.random()) < 0.2:
                    amt = min(self.heat_cost, float(a["energy"][i]) - 40)
                    if amt > 0:
                        self._honest_pay_heat(i, amt, obs, target)
            else:
                best = None
                bestb = 0.0
                for cid, _mq in detected:
                    bb = float(self._benefit(i, int(cid)))
                    if bb > bestb:
                        bestb = bb
                        best = int(cid)
                if best is None:
                    continue
                p = 0.2 / (1.0 + _math.exp(-max(-20.0, min(20.0, bestb - 1.5)))) + 0.005
                if float(sim.rng.random()) < p:
                    amt = min(self.heat_cost, float(a["energy"][i]) - 40)
                    if amt > 0:
                        self._honest_pay_heat(i, amt, obs, int(best))

    # --- fire ------------------------------------------------------------
    def _hot_cells(self):
        return np.flatnonzero(self.T_cell >= self.ignition_T)

    def _burn_cell(self, cell):
        """Try one exothermic fuel+oxidiser reaction in a hot cell at T_cell.
        Per-cause misses are counted (no fuel / missing co-reactant /
        below barrier incl. Arrhenius/react rejections) so ignition failure
        is diagnosable instead of silent. Returns net heat added (>= 0)."""
        if getattr(self, "formation", False):
            return self._burn_cell_formation(cell)
        chem = self.sim.chem
        T = float(self.T_cell[cell])
        present = {}
        for s in range(self.K):
            c = int(self.pool_cid[cell, s])
            q = float(self.pool_qty[cell, s])
            if c >= 0 and q > 0:
                present[c] = present.get(c, 0.0) + q
        if not present:
            self.fire_no_fuel += 1
            return 0.0
        fuels = [f for f in present
                 if f in self.fire_rxns and self.fire_rxns[f].dG < -0.05]
        if not fuels:
            # No applicable fuel+oxidiser reaction for what is actually here
            # (e.g. trash cids the init search never saw).
            self.fire_no_fuel += 1
            return 0.0
        hot = [f for f in fuels
               if T >= max(float(self.fire_rxns[f].barrier),
                           self.ignition_T)]
        if not hot:
            self.fire_below_barrier += 1
            return 0.0
        missed_rate = False
        missed_coreactant = False
        failed_react = False
        for fuel in hot:
            rxn = self.fire_rxns[fuel]
            rate = arrhenius(float(rxn.barrier), T)
            if self.rng.random() > rate:
                missed_rate = True
                continue
            avail = {}
            for c, q in rxn.consumes.items():
                if c == self.ox_cid:
                    # Atmospheric oxidiser: infinite reservoir, rate-limited
                    # per tick by ox_per_tick (never a missing reactant).
                    avail[c] = self.ox_per_tick
                else:
                    avail[c] = present.get(c, 0.0)
            try:
                extent = min(1.0, min(avail.get(c, 0) / q
                                      for c, q in rxn.consumes.items()))
            except ZeroDivisionError:
                continue
            extent = min(extent, self.burn_cap)
            if extent <= 1e-6:
                if any(c != self.ox_cid and avail.get(c, 0) <= 0
                       for c in rxn.consumes):
                    missed_coreactant = True
                else:
                    missed_rate = True
                continue
            energy_in = float(rxn.barrier) * extent
            reactants = {c: avail[c] / extent for c in rxn.consumes}
            res = chem.react(reactants, rxn, energy_in / extent
                             if extent else 0.0)
            if not res.ok:
                failed_react = True
                continue
            # consume fuel lumps; oxidiser comes from the atmosphere
            for c, q in res.consumed.items():
                if c != self.ox_cid:
                    self.take(cell, c, q * extent)
                else:
                    self._atm_atoms = self._atm_atoms - self._counts(c) * (
                        q * extent)
            # products: small compounds leave as gas, rest become ash lumps
            for c, q in res.produced.items():
                atoms, _ = chem.graph(int(c))
                if len(atoms) <= 2:
                    self._atm_atoms = self._atm_atoms + self._counts(c) * (
                        q * extent)
                else:
                    self.put(cell, int(c), q * extent)
            heat = float(res.heat) * extent
            net = max(0.0, heat - energy_in)
            self.T_cell[cell] += net / self.heat_cap
            fuel_mass = sum(chem.mass(c) * q for c, q in res.consumed.items()
                            if c != self.ox_cid) * extent
            self.burned_mass += fuel_mass
            self._burned_mark[cell] += fuel_mass
            self.fire_events += 1
            if cell not in self._ignited:
                self._ignited.add(cell)
                self.ignitions += 1
            self.sim.energy_heat += net
            # T_cell above already holds the heat. Forward it to the sim
            # ONLY when another layer owns the temperature field (e.g.
            # physics); otherwise heat_sink would add it to T_cell twice.
            if self._other_owns_temperature():
                try:
                    self.sim.heat_sink(np.array([cell], dtype=np.int64),
                                       np.array([net], dtype=np.float64))
                except Exception:
                    pass
            return net
        # Every applicable fuel missed this tick: attribute one cause.
        if missed_coreactant:
            self.fire_no_oxidiser += 1
        elif failed_react or missed_rate:
            self.fire_below_barrier += 1
        return 0.0

    def _fuel_lump_T(self, cell, fuel):
        """Hottest lump temperature among slots holding fuel in cell
        (unified kinetics). None when the fuel has no live lump."""
        self._ensure_U_lump()
        cell, fuel = int(cell), int(fuel)
        best = None
        for s in range(self.K):
            if int(self.pool_cid[cell, s]) != fuel:
                continue
            q = float(self.pool_qty[cell, s])
            if not q > 0:
                continue
            try:
                nat = float(np.sum(self._counts(fuel)))
            except Exception:
                continue
            C = 3.0 * float(K_B) * nat * q
            if not C > 0:
                continue
            T = float(self.U_lump[cell, s]) / C
            if best is None or T > best:
                best = T
        return best

    def _burn_cell_unified(self, cell):
        """K3a unified-heat burn: the same exothermic fuel+oxidiser routes as
        _burn_cell_formation, but the fuel lump's own (hottest) temperature
        decides the barrier check and the rate, activation is borrowed from
        the fuel lump, and reactant heat plus released heat (-dH*extent) goes
        into the product lumps / the fuel lump (gas share warms the cell).
        U_lump + U conserved exactly. The threshold path is untouched."""
        chem = self.sim.chem
        cell = int(cell)
        self._ensure_U_lump()
        self._refresh_C()
        present = {}
        for s in range(self.K):
            c = int(self.pool_cid[cell, s])
            q = float(self.pool_qty[cell, s])
            if c >= 0 and q > 0:
                present[c] = present.get(c, 0.0) + q
        if not present:
            self.fire_no_fuel += 1
            return 0.0
        cands = []
        for f, q in present.items():
            if f == int(self.ox_cid) or f < chem.n_elements:
                continue
            for rxn in self.fire_lists.get(int(f), ([self.fire_rxns[f]] if f in self.fire_rxns else [])):
                try:
                    if self.ox_cid not in rxn.consumes or not rxn.dG < -0.05:
                        continue
                    dh = (sum(chem.formation_energy(c) * qq for c, qq in rxn.produces.items())
                          - sum(chem.formation_energy(c) * qq for c, qq in rxn.consumes.items()))
                    if not dh < 0:
                        continue
                    if not all((c == self.ox_cid or c in present) for c in rxn.consumes if c != self.ox_cid):
                        continue
                    if any(c < chem.n_elements and c != self.ox_cid for c in rxn.consumes):
                        continue
                    Tf = self._fuel_lump_T(cell, f)
                    if Tf is None or Tf < max(float(rxn.barrier), self.ignition_T):
                        continue
                    cands.append((f, rxn, dh, Tf))
                except Exception:
                    continue
        if not cands:
            any_fuel = any((f in self.fire_rxns or f in self.fire_lists) and
                           any(self.ox_cid in r.consumes for r in
                               (self.fire_lists.get(f, []) + ([self.fire_rxns[f]] if f in self.fire_rxns else [])))
                           for f in present if f != int(self.ox_cid) and f >= chem.n_elements)
            if any_fuel:
                self.fire_below_barrier += 1
            else:
                self.fire_no_fuel += 1
            return 0.0
        missed_rate = False
        missed_coreactant = False
        failed_react = False
        for fuel, rxn, dh, Tf in cands:
            rate = arrhenius(float(rxn.barrier), Tf)
            if self.rng.random() > rate:
                missed_rate = True
                continue
            avail = {}
            for c, q in rxn.consumes.items():
                if c == self.ox_cid:
                    avail[c] = self.ox_per_tick
                else:
                    avail[c] = present.get(c, 0.0)
            try:
                extent = min(1.0, min(avail.get(c, 0) / q for c, q in rxn.consumes.items()))
            except ZeroDivisionError:
                continue
            extent = min(extent, self.burn_cap)
            if extent <= 1e-6:
                if any(c != self.ox_cid and avail.get(c, 0) <= 0 for c in rxn.consumes):
                    missed_coreactant = True
                else:
                    missed_rate = True
                continue
            need = float(rxn.barrier) * extent
            # hottest fuel slot lends the activation heat
            fslot = -1
            fbest = None
            for s in range(self.K):
                if int(self.pool_cid[cell, s]) != int(fuel):
                    continue
                if not float(self.pool_qty[cell, s]) > 0:
                    continue
                try:
                    nat = float(np.sum(self._counts(int(fuel))))
                    C = 3.0 * float(K_B) * nat * float(self.pool_qty[cell, s])
                    T = float(self.U_lump[cell, s]) / C if C > 0 else None
                except Exception:
                    T = None
                if T is not None and (fbest is None or T > fbest):
                    fbest = T
                    fslot = s
            if fslot < 0 or float(self.U_lump[cell, fslot]) < need - 1e-12:
                failed_react = True
                continue
            reactants = {c: avail[c] / extent for c in rxn.consumes}
            res = chem.react(reactants, rxn, float(rxn.barrier), T=Tf)
            if not res.ok:
                failed_react = True
                continue
            self.U_lump[cell, fslot] = float(self.U_lump[cell, fslot]) - need
            H_cons = 0.0
            for c, q in res.consumed.items():
                if c != self.ox_cid:
                    _got, Qc = self._unified_consume(cell, c, q * extent)
                    H_cons += Qc
                else:
                    self._atm_atoms = self._atm_atoms - self._counts(c) * (q * extent)
                    try:
                        self._atm_H -= float(chem.formation_energy(int(c))) * float(q * extent)
                    except Exception:
                        pass
            released = float(res.released) * extent
            heat = float(res.heat) * extent
            total_in = H_cons + released + heat
            ash = []  # (slot, C_lump) product lumps staying in the cell
            gasC = 0.0
            for c, q in res.produced.items():
                atoms, _ = chem.graph(int(c))
                if len(atoms) <= 2:
                    self._atm_atoms = self._atm_atoms + self._counts(c) * (q * extent)
                    try:
                        self._atm_H += float(chem.formation_energy(int(c))) * float(q * extent)
                    except Exception:
                        pass
                    try:
                        gasC += 3.0 * float(K_B) * float(np.sum(self._counts(int(c)))) * float(q * extent)
                    except Exception:
                        pass
                else:
                    self._put_raw(cell, int(c), q * extent)
                    for s in range(self.K):
                        if int(self.pool_cid[cell, s]) == int(c) \
                                and float(self.pool_qty[cell, s]) > 0:
                            try:
                                C = 3.0 * float(K_B) * float(np.sum(self._counts(int(c)))) \
                                    * float(self.pool_qty[cell, s])
                            except Exception:
                                C = 0.0
                            if C > 0:
                                ash.append((s, C))
                            break
            recips = list(ash)
            if fslot >= 0 and int(self.pool_cid[cell, fslot]) == int(fuel) \
                    and float(self.pool_qty[cell, fslot]) > 0:
                try:
                    Cf = 3.0 * float(K_B) * float(np.sum(self._counts(int(fuel)))) \
                        * float(self.pool_qty[cell, fslot])
                except Exception:
                    Cf = 0.0
                if Cf > 0:
                    recips.append((fslot, Cf))
            W = gasC + sum(C for _, C in recips)
            if W > 0:
                for s, C in recips:
                    self.U_lump[cell, s] = float(self.U_lump[cell, s]) \
                        + total_in * (C / W)
                if gasC > 0:
                    self.U[cell] = float(self.U[cell]) + total_in * (gasC / W)
            else:
                self.U[cell] = float(self.U[cell]) + total_in
            try:
                cc = float(np.asarray(self._C, dtype=np.float64)[cell])
            except Exception:
                cc = 0.0
            if cc > 0:
                self.T_cell[cell] = float(self.U[cell]) / cc
            fuel_mass = sum(chem.mass(c) * q for c, q in res.consumed.items()
                            if c != self.ox_cid) * extent
            self.burned_mass += fuel_mass
            self._burned_mark[cell] += fuel_mass
            self.fire_events += 1
            if cell not in self._ignited:
                self._ignited.add(cell)
                self.ignitions += 1
            return float(-dh * extent)
        if missed_coreactant:
            self.fire_no_oxidiser += 1
        elif failed_react or missed_rate:
            self.fire_below_barrier += 1
        return 0.0

    def _burn_cell_formation(self, cell):
        """Formation-mode fire: borrow barrier from U, return both outputs to U."""
        if self._unified_active():
            return self._burn_cell_unified(cell)
        chem = self.sim.chem
        cell = int(cell)
        if self._composition_active():
            self._refresh_C()
            T = float(np.asarray(self.U, dtype=np.float64)[cell]
                      / np.asarray(self._C, dtype=np.float64)[cell])
        else:
            T = float(self.U[cell] / float(self.heat_cap))
        present = {}
        for s in range(self.K):
            c = int(self.pool_cid[cell, s])
            q = float(self.pool_qty[cell, s])
            if c >= 0 and q > 0:
                present[c] = present.get(c, 0.0) + q
        if not present:
            self.fire_no_fuel += 1
            return 0.0
        # thermal routes: consume ox + non-ox, dH<0, dG<-0.05, non-atm reactants present
        cands = []
        for f, q in present.items():
            if f == int(self.ox_cid) or f < chem.n_elements:
                continue
            for rxn in self.fire_lists.get(int(f), ([self.fire_rxns[f]] if f in self.fire_rxns else [])):
                try:
                    if self.ox_cid not in rxn.consumes or not rxn.dG < -0.05:
                        continue
                    dh = (sum(chem.formation_energy(c) * qq for c, qq in rxn.produces.items())
                          - sum(chem.formation_energy(c) * qq for c, qq in rxn.consumes.items()))
                    if not dh < 0:
                        continue
                    if not all((c == self.ox_cid or c in present) for c in rxn.consumes if c != self.ox_cid):
                        continue
                    if any(c < chem.n_elements and c != self.ox_cid for c in rxn.consumes):
                        continue
                    if T < max(float(rxn.barrier), self.ignition_T):
                        continue
                    cands.append((f, rxn, dh))
                except Exception:
                    continue
        if not cands:
            # distinguish no-fuel vs below-barrier
            any_fuel = any((f in self.fire_rxns or f in self.fire_lists) and
                           any(self.ox_cid in r.consumes for r in
                               (self.fire_lists.get(f, []) + ([self.fire_rxns[f]] if f in self.fire_rxns else [])))
                           for f in present if f != int(self.ox_cid) and f >= chem.n_elements)
            if any_fuel:
                self.fire_below_barrier += 1
            else:
                self.fire_no_fuel += 1
            return 0.0
        missed_rate = False
        missed_coreactant = False
        failed_react = False
        for fuel, rxn, dh in cands:
            rate = arrhenius(float(rxn.barrier), T)
            if self.rng.random() > rate:
                missed_rate = True
                continue
            avail = {}
            for c, q in rxn.consumes.items():
                if c == self.ox_cid:
                    avail[c] = self.ox_per_tick
                else:
                    avail[c] = present.get(c, 0.0)
            try:
                extent = min(1.0, min(avail.get(c, 0) / q for c, q in rxn.consumes.items()))
            except ZeroDivisionError:
                continue
            extent = min(extent, self.burn_cap)
            if extent <= 1e-6:
                if any(c != self.ox_cid and avail.get(c, 0) <= 0 for c in rxn.consumes):
                    missed_coreactant = True
                else:
                    missed_rate = True
                continue
            need = float(rxn.barrier) * extent
            if float(self.U[cell]) < need - 1e-12:
                # borrow only if sufficient
                failed_react = True
                continue
            reactants = {c: avail[c] / extent for c in rxn.consumes}
            if self._composition_active():
                Tnow = float(np.asarray(self.U, dtype=np.float64)[cell]
                             / np.asarray(self._C, dtype=np.float64)[cell])
            else:
                Tnow = float(self.U[cell] / float(self.heat_cap))
            res = chem.react(reactants, rxn, float(rxn.barrier), T=Tnow)
            if not res.ok:
                failed_react = True
                continue
            # borrow activation from local U
            self.U[cell] -= need
            released = float(res.released) * extent
            heat = float(res.heat) * extent
            self.U[cell] += released + heat
            # net chemical heat is -dH*extent (borrow returned via outputs)
            # Internal transfers: matter stays in the cell/atmosphere system,
            # so no exterior sensible-heat booking (raw variants).
            for c, q in res.consumed.items():
                if c != self.ox_cid:
                    self._take_raw(cell, c, q * extent)
                else:
                    self._atm_atoms = self._atm_atoms - self._counts(c) * (q * extent)
                    try:
                        self._atm_H -= float(chem.formation_energy(int(c))) * float(q * extent)
                    except Exception:
                        pass
            for c, q in res.produced.items():
                atoms, _ = chem.graph(int(c))
                if len(atoms) <= 2:
                    self._atm_atoms = self._atm_atoms + self._counts(c) * (q * extent)
                    try:
                        self._atm_H += float(chem.formation_energy(int(c))) * float(q * extent)
                    except Exception:
                        pass
                else:
                    self._put_raw(cell, int(c), q * extent)
            if self._composition_active():
                self._refresh_C()
            else:
                self._sync_T_from_U()
            fuel_mass = sum(chem.mass(c) * q for c, q in res.consumed.items()
                            if c != self.ox_cid) * extent
            self.burned_mass += fuel_mass
            self._burned_mark[cell] += fuel_mass
            self.fire_events += 1
            if cell not in self._ignited:
                self._ignited.add(cell)
                self.ignitions += 1
            # no second heat_sink delivery; no exported double count
            return float(-dh * extent)
        if missed_coreactant:
            self.fire_no_oxidiser += 1
        elif failed_react or missed_rate:
            self.fire_below_barrier += 1
        return 0.0

    def _is_fuel_cell(self, cell):
        return any(self.fire_rxns.get(int(c)) is not None
                   for c in self.pool_cid[cell] if c >= 0)

    # --- hooks -------------------------------------------------------------
    def on_death(self, idx):
        # Corpses/inventory already enter eco waste via Sim._die; the
        # scavenging flow below moves them into lumps (trash goes in here).
        self.trash_seen += len(np.atleast_1d(np.asarray(idx)))

    def _other_owns_temperature(self):
        for layer in self.sim.layers:
            if layer is self:
                continue
            try:
                if layer.cell_temperature(np.array([0])) is not None:
                    return True
            except Exception:
                continue
        return False

    def heat_sink(self, cell_array, q_array):
        """External reaction heat warms our lumps -- unless another layer
        owns the temperature field (then it already accounts for it)."""
        if self._other_owns_temperature():
            return
        cells = np.atleast_1d(np.asarray(cell_array, dtype=np.int64))
        qs = np.atleast_1d(np.asarray(q_array, dtype=np.float64))
        for c, q in zip(cells, qs):
            if 0 <= int(c) < self.C:
                if getattr(self, "formation", False):
                    self.U[int(c)] += float(q)
                    self._sync_T_from_U()
                else:
                    self.T_cell[int(c)] += float(q) / self.heat_cap

    def cell_temperature(self, cells):
        return np.asarray(
            self.T_cell[np.atleast_1d(np.asarray(cells, dtype=np.int64))],
            dtype=np.float32)

    def before_step(self):
        if getattr(self, "formation", False):
            return self._before_step_formation()
        # weathering: lumps dissolve ONLY into their actual atoms in stock
        sim, eco = self.sim, self.sim.eco
        T = self.T_cell
        for cid in np.unique(self.pool_cid):
            if cid < 0:
                continue
            mask = self.pool_cid == cid
            before = np.where(mask, self.pool_qty, 0).astype(np.float64)
            try:
                retention = eco.weathering_retention(int(cid), T)
            except Exception:
                retention = eco.weathering_retention(int(cid))
            retention = np.broadcast_to(
                np.asarray(retention, dtype=np.float64).reshape(-1, 1),
                mask.shape)
            self.pool_qty[mask] *= retention[mask].astype(np.float32)
            lost = (before - np.where(mask, self.pool_qty, 0)).sum(axis=1)
            if float(np.abs(lost).sum()) <= 0:
                continue
            counts = self._counts(int(cid))
            eco.stock += (lost[:, None] * counts).astype(np.float32)
            self.mineralized_mass += float(
                (lost * sim.chem.mass(int(cid))).sum())
            heat = lost * sim.chem.exergy_value(int(cid))
            sim.energy_heat += float(heat.sum())
        # clear emptied slots
        empty = (self.pool_qty <= 1e-9) & (self.pool_cid >= 0)
        self.pool_cid[empty] = -1
        self.pool_qty[empty] = 0.0

    def _before_step_formation(self):
        """Formation weathering through the shared per-cell solar work budget."""
        sim, eco = self.sim, self.sim.eco
        self._refresh_C()
        T = self.T_cell
        for cid in np.unique(self.pool_cid):
            if cid < 0:
                continue
            cid = int(cid)
            try:
                retention = np.asarray(eco.weathering_retention(cid, T),
                                       dtype=np.float64)
            except Exception:
                retention = np.asarray(eco.weathering_retention(cid),
                                       dtype=np.float64)
            retention = np.broadcast_to(retention.reshape(-1), (self.C,))
            for cell in range(self.C):
                q = float(np.where(self.pool_cid[cell] == cid,
                                   self.pool_qty[cell], 0).sum())
                if q <= 0:
                    continue
                want = q * (1.0 - float(retention[cell]))
                if want <= 1e-12:
                    continue
                H = float(sim.chem.formation_energy(cid))
                dH = -H * want
                if dH > 0:
                    try:
                        paid = eco._pay_solar(cell, dH)
                    except Exception:
                        paid = 0.0
                    if paid < dH - 1e-12:
                        want = want * (paid / dH) if dH > 0 else 0.0
                        if want <= 1e-12:
                            continue
                        dH = -H * want
                # commit
                rem = want
                unified = self._unified_active()
                if unified:
                    self._ensure_U_lump()
                for s in range(self.K):
                    if rem <= 0:
                        break
                    if int(self.pool_cid[cell, s]) != cid:
                        continue
                    take = min(float(self.pool_qty[cell, s]), rem)
                    if unified and take > 0:
                        # decayed matter stays in the cell: its heat moves
                        # to the cell (same-T split, ledger-neutral).
                        Q = self._lump_split_heat(cell, s, take, float(
                            self.pool_qty[cell, s]))
                        self.U[cell] = float(self.U[cell]) + Q
                    self.pool_qty[cell, s] = self._qty(float(self.pool_qty[cell, s]) - take)
                    rem -= take
                    if float(self.pool_qty[cell, s]) <= 1e-9:
                        self.pool_cid[cell, s] = -1
                        self.pool_qty[cell, s] = 0.0
                        if unified:
                            # slot emptied below the dust floor: any rounding
                            # residue heat returns to the cell.
                            self.U[cell] = float(self.U[cell]) + float(
                                self.U_lump[cell, s])
                            self.U_lump[cell, s] = 0.0
                done = want - max(0.0, rem)
                if done > 0:
                    counts = self._counts(cid)
                    eco.stock[cell] += (counts * done).astype(np.float32)
                    self.mineralized_mass += float(done * sim.chem.mass(cid))
                    if dH < 0:
                        try:
                            eco._formation_export += -(dH * (done / want) if want > 0 else 0.0)
                        except Exception:
                            pass
        empty = (self.pool_qty <= 1e-9) & (self.pool_cid >= 0)
        if self._unified_active():
            # cleared slots return any residual heat to their cells.
            self._ensure_U_lump()
            res = (np.asarray(self.U_lump, dtype=np.float64)
                   * empty.astype(np.float64)).sum(axis=1)
            self.U = np.asarray(self.U, dtype=np.float64) + res
            self.U_lump[empty] = 0.0
        self.pool_cid[empty] = -1
        self.pool_qty[empty] = 0.0
        if self._composition_active():
            # Weathering moved matter pool<->eco within cells; refresh C.
            self._refresh_C()

    def after_step(self):
        if getattr(self, "formation", False):
            return self._after_step_formation()
        if getattr(self, "honest_sensing", False):
            sim, a = self.sim, self.sim.a
            self._refresh_fire_search()
            for cell in self._hot_cells():
                self._burn_cell(int(cell))
            w = int(sim.cfg.width)
            T2 = self.T_cell.copy()
            Tn = T2.reshape(int(sim.cfg.height), w)
            lap = np.zeros_like(Tn)
            lap[:, 1:] += Tn[:, :-1]
            lap[:, :-1] += Tn[:, 1:]
            lap[1:, :] += Tn[:-1, :]
            lap[:-1, :] += Tn[1:, :]
            deg = np.zeros_like(Tn)
            deg[:, 1:] += 1
            deg[:, :-1] += 1
            deg[1:, :] += 1
            deg[:-1, :] += 1
            mean_nb = np.divide(lap, np.maximum(deg, 1), out=Tn.copy(),
                                where=deg > 0)
            Tn += self.diffusion_rate * (mean_nb - Tn)
            Tn += self.cooling_rate * (T_AMBIENT - Tn)
            self.T_cell = Tn.ravel()
            alive = np.flatnonzero(a["alive"])
            if len(alive):
                cells = (a["y"][alive].astype(int) * w
                         + a["x"][alive].astype(int))
                excess = self.T_cell[cells] - self.tolerable_T
                hot = excess > 0
                if np.any(hot):
                    rows = alive[hot]
                    a["health"][rows] = np.maximum(
                        0.0, a["health"][rows] - 0.02 * excess[hot]).astype(
                            np.float32)
                self._scavenge()
                self._honest_credit(alive)
                self._run_afford_honest(alive)
            else:
                self._honest_credit(alive)
            return
        sim, a = self.sim, self.sim.a
        # fire on hot cells (refresh the fuel search first so newly arrived
        # compounds are searchable, then burn)
        self._refresh_fire_search()
        for cell in self._hot_cells():
            self._burn_cell(int(cell))
        # heat diffusion + loss to sink
        w = int(sim.cfg.width)
        T2 = self.T_cell.copy()
        Tn = T2.reshape(int(sim.cfg.height), w)
        lap = np.zeros_like(Tn)
        lap[:, 1:] += Tn[:, :-1]
        lap[:, :-1] += Tn[:, 1:]
        lap[1:, :] += Tn[:-1, :]
        lap[:-1, :] += Tn[1:, :]
        deg = np.zeros_like(Tn)
        deg[:, 1:] += 1
        deg[:, :-1] += 1
        deg[1:, :] += 1
        deg[:-1, :] += 1
        mean_nb = np.divide(lap, np.maximum(deg, 1), out=Tn.copy(),
                            where=deg > 0)
        Tn += self.diffusion_rate * (mean_nb - Tn)
        Tn += self.cooling_rate * (T_AMBIENT - Tn)
        self.T_cell = Tn.ravel()
        # heat damage: ordinary hook, proportional to excess temperature
        alive = np.flatnonzero(a["alive"])
        if len(alive):
            cells = (a["y"][alive].astype(int) * w
                     + a["x"][alive].astype(int))
            excess = self.T_cell[cells] - self.tolerable_T
            hot = excess > 0
            if np.any(hot):
                rows = alive[hot]
                a["health"][rows] = np.maximum(
                    0.0, a["health"][rows] - 0.02 * excess[hot]).astype(
                        np.float32)
            # trash absorption at the physical (Arrhenius) decay rate into
            # lumps; replaces the round-1 strided fixed-amount scavenger.
            self._scavenge()
            self._run_afford(alive)
        #_learning from witnessed fire outcomes only. Round 1 wrote a
        # zero-target memory on every expiry, so most "learning updates"
        # came from unrewarded heats; expiry now only counts down the
        # pending heat (expired) without teaching.
        by_id = {int(a["id"][i]): int(i) for i in alive}
        for key, rec in list(self.pending.items()):
            aid, cell = key
            if aid not in by_id:
                del self.pending[key]
                continue
            i = by_id[aid]
            gained = self._burned_mark[cell] - rec["burned"]
            if gained > 0.01:
                fuel = next((int(c) for c in self.pool_cid[cell]
                             if c >= 0), self.ox_cid)
                self._learn(i, fuel, gained * 2.0, 1.0)
                del self.pending[key]
            elif sim.tick - rec["tick"] > self.credit_horizon:
                self.expired += 1
                del self.pending[key]

    def _after_step_unified(self):
        """Unified kinetics tick (K3b): one ``kinetics.step`` per cell instead
        of ``_refresh_fire_search`` / ``_hot_cells`` / ``_burn_cell*``.

        ``ignition_T``, ``fire_rxns`` and ``_probe_fire_cid`` are not used;
        ``ox_cid`` reacts only as present atmosphere matter. Metric names are
        kept: ``pool_ignitions`` counts distinct cells where a lump's T rose
        above its value at the start of the tick through net exothermic
        release (released heat exceeding the heat removed with the reactants);
        ``pool_burned_mass`` / ``_burned_mark`` accumulate lump mass consumed
        by kinetics; ``pool_fire_events`` counts reaction applications.
        """
        from . import kinetics as _kin
        sim, a = self.sim, self.sim.a
        honest = bool(getattr(self, "honest_sensing", False))
        self._refresh_C()
        self._ensure_U_lump()
        # snapshot lump temperatures at tick start for the ignition metric
        try:
            Cl0 = self._lump_C()
            Ul0 = np.asarray(self.U_lump, dtype=np.float64)
            with np.errstate(divide="ignore", invalid="ignore"):
                Tl0 = np.where(Cl0 > 0, Ul0 / np.maximum(Cl0, 1e-300), 0.0)
        except Exception:
            Tl0 = None
        for cell in range(self.C):
            try:
                stats = _kin.step(self, int(cell))
            except Exception:
                continue
            try:
                burned = float(stats.get("burned", 0.0))
                ev = int(stats.get("events", 0))
            except Exception:
                burned, ev = 0.0, 0
            if burned > 0:
                self.burned_mass += burned
                try:
                    self._burned_mark[int(cell)] += burned
                except Exception:
                    pass
            if ev > 0:
                self.fire_events += ev
        # ignitions: lump T rose vs tick start through net exothermic release
        try:
            Cl1 = self._lump_C()
            Ul1 = np.asarray(self.U_lump, dtype=np.float64)
            with np.errstate(divide="ignore", invalid="ignore"):
                Tl1 = np.where(Cl1 > 0, Ul1 / np.maximum(Cl1, 1e-300), 0.0)
            if Tl0 is not None and Tl0.shape == Tl1.shape:
                live = (self.pool_cid >= 0) & (np.asarray(
                    self.pool_qty, dtype=np.float64) > 0)
                rose = (Tl1 > Tl0 + 1e-12) & live
                cells = sorted(set(int(c) for c in np.flatnonzero(rose.any(axis=1))))
                for c in cells:
                    if c not in self._ignited:
                        self._ignited.add(c)
                        self.ignitions += 1
        except Exception:
            pass
        # conservative edge flows on unique right/down edges, per-cell C
        self._refresh_C()
        # K3a lump<->cell exchange before edge diffusion and cooling.
        self._lump_exchange()
        w = int(sim.cfg.width)
        h = int(sim.cfg.height)
        Cc = np.asarray(self._C, dtype=np.float64)
        T = np.asarray(self.U, dtype=np.float64) / Cc
        dU = np.zeros(self.C, dtype=np.float64)
        rate = float(self.diffusion_rate)
        for y in range(h):
            for x in range(w):
                i = y * w + x
                Ti = float(T[i])
                if x + 1 < w:
                    j = y * w + (x + 1)
                    Q = rate * (Cc[i] * Cc[j] / (Cc[i] + Cc[j])) * (Ti - float(T[j]))
                    dU[i] -= Q
                    dU[j] += Q
                if y + 1 < h:
                    j = (y + 1) * w + x
                    Q = rate * (Cc[i] * Cc[j] / (Cc[i] + Cc[j])) * (Ti - float(T[j]))
                    dU[i] -= Q
                    dU[j] += Q
        self.U = np.asarray(self.U, dtype=np.float64) + dU
        # cooling to the bath (signed exterior balance)
        Tamb = float(T_AMBIENT)
        T2 = np.asarray(self.U, dtype=np.float64) / Cc
        flow = float(self.cooling_rate) * Cc * (T2 - Tamb)
        self.U -= flow
        self._bath_exchange += float(flow.sum())
        self._exported_heat += float(np.sum(np.maximum(flow, 0.0)))
        self._sync_T_from_U()
        alive = np.flatnonzero(a["alive"])
        if len(alive):
            cells = (a["y"][alive].astype(int) * w
                     + a["x"][alive].astype(int))
            excess = self.T_cell[cells] - self.tolerable_T
            hot = excess > 0
            if np.any(hot):
                rows = alive[hot]
                a["health"][rows] = np.maximum(
                    0.0, a["health"][rows] - 0.02 * excess[hot]).astype(
                        np.float32)
            self._scavenge()
            if honest:
                self._honest_credit(alive)
                self._run_afford_honest(alive)
            else:
                self._run_afford(alive)
        else:
            if honest:
                self._honest_credit(alive)
            return
        if honest:
            return
        by_id = {int(a["id"][i]): int(i) for i in alive}
        for key, rec in list(self.pending.items()):
            aid, cell = key
            if aid not in by_id:
                del self.pending[key]
                continue
            i = by_id[aid]
            gained = self._burned_mark[cell] - rec["burned"]
            if gained > 0.01:
                fuel = next((int(c) for c in self.pool_cid[cell]
                             if c >= 0), self.ox_cid)
                self._learn(i, fuel, gained * 2.0, 1.0)
                del self.pending[key]
            elif sim.tick - rec["tick"] > self.credit_horizon:
                self.expired += 1
                del self.pending[key]

    def _after_step_composition(self):
        """Formation tick with per-cell heat capacities.

        Same structure as _after_step_formation but with C_c per cell:
        T_c = U_c / C_c; edge conductance rate*Ci*Cj/(Ci+Cj) (reduces to the
        legacy rate*Ccap/2 for uniform C); cooling flow cooling_rate*C_c*
        (T_c - T_AMBIENT) booked to the same exterior balances. Tails
        (damage/scavenge/afford/pending) mirror the constant-mode branches.
        """
        sim, a = self.sim, self.sim.a
        honest = bool(getattr(self, "honest_sensing", False))
        if self._unified_active():
            self._after_step_unified()
            return
        self._refresh_fire_search()
        for cell in self._hot_cells():
            self._burn_cell(int(cell))
        # conservative edge flows on unique right/down edges, per-cell C
        self._refresh_C()
        if self._unified_active():
            # K3a lump<->cell exchange before edge diffusion and cooling.
            self._lump_exchange()
        w = int(sim.cfg.width)
        h = int(sim.cfg.height)
        Cc = np.asarray(self._C, dtype=np.float64)
        T = np.asarray(self.U, dtype=np.float64) / Cc
        dU = np.zeros(self.C, dtype=np.float64)
        rate = float(self.diffusion_rate)
        for y in range(h):
            for x in range(w):
                i = y * w + x
                Ti = float(T[i])
                if x + 1 < w:
                    j = y * w + (x + 1)
                    Q = rate * (Cc[i] * Cc[j] / (Cc[i] + Cc[j])) * (Ti - float(T[j]))
                    dU[i] -= Q
                    dU[j] += Q
                if y + 1 < h:
                    j = (y + 1) * w + x
                    Q = rate * (Cc[i] * Cc[j] / (Cc[i] + Cc[j])) * (Ti - float(T[j]))
                    dU[i] -= Q
                    dU[j] += Q
        self.U = np.asarray(self.U, dtype=np.float64) + dU
        # cooling to the bath (signed exterior balance)
        Tamb = float(T_AMBIENT)
        T2 = np.asarray(self.U, dtype=np.float64) / Cc
        flow = float(self.cooling_rate) * Cc * (T2 - Tamb)
        self.U -= flow
        self._bath_exchange += float(flow.sum())
        self._exported_heat += float(np.sum(np.maximum(flow, 0.0)))
        # bath supply when T<1 is a negative export already in signed balance;
        # only positive cooling counts as exported heat above.
        self._sync_T_from_U()
        alive = np.flatnonzero(a["alive"])
        if len(alive):
            cells = (a["y"][alive].astype(int) * w
                     + a["x"][alive].astype(int))
            excess = self.T_cell[cells] - self.tolerable_T
            hot = excess > 0
            if np.any(hot):
                rows = alive[hot]
                a["health"][rows] = np.maximum(
                    0.0, a["health"][rows] - 0.02 * excess[hot]).astype(
                        np.float32)
            self._scavenge()
            if honest:
                self._honest_credit(alive)
                self._run_afford_honest(alive)
            else:
                self._run_afford(alive)
        else:
            if honest:
                self._honest_credit(alive)
            return
        if honest:
            return
        by_id = {int(a["id"][i]): int(i) for i in alive}
        for key, rec in list(self.pending.items()):
            aid, cell = key
            if aid not in by_id:
                del self.pending[key]
                continue
            i = by_id[aid]
            gained = self._burned_mark[cell] - rec["burned"]
            if gained > 0.01:
                fuel = next((int(c) for c in self.pool_cid[cell]
                             if c >= 0), self.ox_cid)
                self._learn(i, fuel, gained * 2.0, 1.0)
                del self.pending[key]
            elif sim.tick - rec["tick"] > self.credit_horizon:
                self.expired += 1
                del self.pending[key]

    def _after_step_formation(self):
        if self._composition_active():
            return self._after_step_composition()
        sim, a = self.sim, self.sim.a
        if getattr(self, "honest_sensing", False):
            self._refresh_fire_search()
            for cell in self._hot_cells():
                self._burn_cell(int(cell))
            w = int(sim.cfg.width)
            h = int(sim.cfg.height)
            T = np.asarray(self.U, dtype=np.float64) / float(self.heat_cap)
            dU = np.zeros(self.C, dtype=np.float64)
            rate = float(self.diffusion_rate)
            Ccap = float(self.heat_cap)
            for y in range(h):
                for x in range(w):
                    i = y * w + x
                    Ti = float(T[i])
                    if x + 1 < w:
                        j = y * w + (x + 1)
                        Q = rate * (Ccap * Ccap / (Ccap + Ccap)) * (Ti - float(T[j]))
                        dU[i] -= Q
                        dU[j] += Q
                    if y + 1 < h:
                        j = (y + 1) * w + x
                        Q = rate * (Ccap * Ccap / (Ccap + Ccap)) * (Ti - float(T[j]))
                        dU[i] -= Q
                        dU[j] += Q
            self.U = np.asarray(self.U, dtype=np.float64) + dU
            Tamb = float(T_AMBIENT)
            T2 = np.asarray(self.U, dtype=np.float64) / Ccap
            flow = float(self.cooling_rate) * Ccap * (T2 - Tamb)
            self.U -= flow
            self._bath_exchange += float(flow.sum())
            self._exported_heat += float(np.sum(np.maximum(flow, 0.0)))
            self._sync_T_from_U()
            alive = np.flatnonzero(a["alive"])
            if len(alive):
                cells = (a["y"][alive].astype(int) * w
                         + a["x"][alive].astype(int))
                excess = self.T_cell[cells] - self.tolerable_T
                hot = excess > 0
                if np.any(hot):
                    rows = alive[hot]
                    a["health"][rows] = np.maximum(
                        0.0, a["health"][rows] - 0.02 * excess[hot]).astype(
                            np.float32)
                self._scavenge()
                self._honest_credit(alive)
                self._run_afford_honest(alive)
            else:
                self._honest_credit(alive)
            return
        self._refresh_fire_search()
        for cell in self._hot_cells():
            self._burn_cell(int(cell))
        # conservative edge flows on unique right/down edges
        w = int(sim.cfg.width)
        h = int(sim.cfg.height)
        T = np.asarray(self.U, dtype=np.float64) / float(self.heat_cap)
        dU = np.zeros(self.C, dtype=np.float64)
        rate = float(self.diffusion_rate)
        Ccap = float(self.heat_cap)
        for y in range(h):
            for x in range(w):
                i = y * w + x
                Ti = float(T[i])
                if x + 1 < w:
                    j = y * w + (x + 1)
                    Q = rate * (Ccap * Ccap / (Ccap + Ccap)) * (Ti - float(T[j]))
                    dU[i] -= Q
                    dU[j] += Q
                if y + 1 < h:
                    j = (y + 1) * w + x
                    Q = rate * (Ccap * Ccap / (Ccap + Ccap)) * (Ti - float(T[j]))
                    dU[i] -= Q
                    dU[j] += Q
        self.U = np.asarray(self.U, dtype=np.float64) + dU
        # cooling to the bath (signed exterior balance)
        Tamb = float(T_AMBIENT)
        T2 = np.asarray(self.U, dtype=np.float64) / Ccap
        flow = float(self.cooling_rate) * Ccap * (T2 - Tamb)
        self.U -= flow
        self._bath_exchange += float(flow.sum())
        self._exported_heat += float(np.sum(np.maximum(flow, 0.0)))
        # bath supply when T<1 is a negative export already in signed balance;
        # only positive cooling counts as exported heat above.
        self._sync_T_from_U()
        alive = np.flatnonzero(a["alive"])
        if len(alive):
            cells = (a["y"][alive].astype(int) * w
                     + a["x"][alive].astype(int))
            excess = self.T_cell[cells] - self.tolerable_T
            hot = excess > 0
            if np.any(hot):
                rows = alive[hot]
                a["health"][rows] = np.maximum(
                    0.0, a["health"][rows] - 0.02 * excess[hot]).astype(
                        np.float32)
            self._scavenge()
            self._run_afford(alive)
        by_id = {int(a["id"][i]): int(i) for i in alive}
        for key, rec in list(self.pending.items()):
            aid, cell = key
            if aid not in by_id:
                del self.pending[key]
                continue
            i = by_id[aid]
            gained = self._burned_mark[cell] - rec["burned"]
            if gained > 0.01:
                fuel = next((int(c) for c in self.pool_cid[cell]
                             if c >= 0), self.ox_cid)
                self._learn(i, fuel, gained * 2.0, 1.0)
                del self.pending[key]
            elif sim.tick - rec["tick"] > self.credit_horizon:
                self.expired += 1
                del self.pending[key]

    def _afford(self, alive):
        """Belief-scored local affordance on decision turns only."""
        # Task C3: in energy-decider mode the turn-level decisions come from
        # decide_energy pool candidates; the private rule never runs.
        if self._decider_is_energy():
            return
        if getattr(self, "honest_sensing", False):
            return self._afford_honest(alive)
        sim, a = self.sim, self.sim.a
        elig = alive[((sim.tick + a["id"][alive]) % sim.decide_period == 0)
                     & ~a["is_player"][alive]
                     & np.isin(a["last_action"][alive],
                               (A_STORE, A_INVEST, A_REST, A_REACT,
                                A_EXPLORE))]
        for i in elig:
            i = int(i)
            cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
            # take: split off believed-valuable pieces
            for s in range(self.K):
                cid = int(self.pool_cid[cell, s])
                qty = float(self.pool_qty[cell, s])
                if cid < 0 or qty <= 0:
                    continue
                b = self.believed_properties(i, cid)
                val = (float(b[P_ENERGY_YIELD]) * 2.0
                       + float(b[P_NUTRITION])) * min(qty, 8.0)
                cost = (0.25 * float(np.log1p(min(qty, 8.0)
                                              * float(b[P_DENSITY]))) + 0.4)
                if val > cost and float(a["energy"][i]) > 45:
                    self.agent_take(i, cid, min(qty, 8.0))
                    break
            # put: drop believed-low-value cargo
            cargo = inv.contents(a, i)
            for cid, qty in cargo.items():
                if qty <= 0.01:
                    continue
                b = self.believed_properties(i, cid)
                keep = qty * (float(b[P_ENERGY_YIELD])
                              + 0.25 * float(b[P_NUTRITION]))
                if keep < 0.5 and a["last_action"][i] in (A_STORE, A_REST):
                    self.agent_put(i, cid, min(qty, 2.0))
                    break
            # heat: paid exploration, scored by believed fuel value
            lumps = [(int(self.pool_cid[cell, s]),
                      float(self.pool_qty[cell, s]))
                     for s in range(self.K)
                     if self.pool_cid[cell, s] >= 0]
            # heat: paid exploration, scored by believed fuel value PLUS the
            # learned burn benefit for that cid. Round 1 heated from believed
            # energy yield alone, so paid heat landed in cells whose fuel had
            # no applicable reaction; witnessed burns now teach the agent
            # which cids are worth heating (fuel perception via memory).
            _heat_gate = (float(self.tolerable_T) if self._unified_active()
                          else float(self.ignition_T))
            if lumps and self.T_cell[cell] < _heat_gate \
                    and float(a["energy"][i]) > 55 * sim.cfg.base_metab:
                best = max(float(self.believed_properties(i, c)[
                    P_ENERGY_YIELD]) * 2.0 + self._benefit(i, c)
                    for c, _ in lumps)
                gain = best - 1.5
                if (gain > 0 or sim.rng.random() < self.exploration) \
                        and sim.rng.random() < 1.0 / (
                            1.0 + np.exp(-np.clip(gain, -20, 20))) \
                        * 0.2 + 0.005:
                    self.heat(i, min(self.heat_cost,
                                     float(a["energy"][i]) - 40))

    # --- accounting -------------------------------------------------------
    def pool_mass(self):
        mask = (self.pool_cid >= 0) & (self.pool_qty > 0)
        if not np.any(mask):
            return 0.0
        total = 0.0
        for cid in np.unique(self.pool_cid[mask]):
            total += float(self.sim.chem.mass(int(cid))) * float(
                self.pool_qty[mask & (self.pool_cid == cid)].sum(
                    dtype=np.float64))
        return float(total)

    def mass_total(self):
        """Lump mass + atmospheric balance (mass taken from / given to the
        infinite reservoir), so fire's gas exchange stays ledger-closed."""
        atm = float(self._atm_atoms @ self.sim.chem.elem_mass)
        return self.pool_mass() + atm

    def metrics(self):
        lumps = int(np.sum((self.pool_cid >= 0) & (self.pool_qty > 0)))
        out = dict(pool_lumps=lumps,
                    pool_lumps_per_cell=lumps / max(1, self.C),
                    pool_merged_mass=float(self.merged_mass),
                    pool_mineralized_mass=float(self.mineralized_mass),
                    pool_fire_events=int(self.fire_events),
                    pool_burned_mass=float(self.burned_mass),
                    pool_ignitions=int(self.ignitions),
                    pool_max_T=float(self.T_cell.max()),
                    pool_mean_T=float(self.T_cell.mean()),
                    pool_heats=int(self.heats),
                    pool_takes=int(self.takes),
                    pool_puts=int(self.puts),
                    pool_heats_no_fuel=int(self.heats_no_fuel),
                    pool_fire_no_fuel=int(self.fire_no_fuel),
                    pool_fire_no_oxidiser=int(self.fire_no_oxidiser),
                    pool_fire_below_barrier=int(self.fire_below_barrier),
                    pool_learning_updates=int(self.learning_updates),
                    pool_expired=int(self.expired),
                    pool_ambiguous=int(getattr(self, "ambiguous", 0)),
                    pool_censored=int(getattr(self, "censored", 0)),
                    pool_positive=int(self.learning_updates),
                    pool_heats_with_route=int(int(self.heats) - int(self.heats_no_fuel)),
                    pool_evictions=int(self.evictions),
                    pool_evicted_mass=float(self.evicted_mass),
                    pool_last_evicted_cid=int(self.last_evicted_cid),
                    pool_last_evicted_qty=float(self.last_evicted_qty),
                    pool_n_fuels=int(len(self.fire_rxns)),
                    pool_mass=float(self.mass_total()),
                    pool_atm_mass=float(
                        self._atm_atoms @ self.sim.chem.elem_mass),
                    pool_trash_seen=int(self.trash_seen))
        if self._unified_active():
            try:
                Tl = self.lump_T()
                live = (self.pool_cid >= 0) & (self.pool_qty > 0)
                out["pool_max_T_lump"] = float(Tl[live].max()) if np.any(live) else float("nan")
                out["pool_U_lump"] = float(np.asarray(self.U_lump, dtype=np.float64).sum())
            except Exception:
                out["pool_max_T_lump"] = float("nan")
                out["pool_U_lump"] = 0.0
        return out

    def diagnose(self):
        """Round-2 structural report: lump-size distribution, share of mass
        in the largest lump, and where eviction picks."""
        mask = (self.pool_cid >= 0) & (self.pool_qty > 0)
        qty = self.pool_qty[mask].astype(np.float64)
        mass = np.zeros_like(qty)
        idx = 0
        for cid in np.unique(self.pool_cid[mask]):
            q = self.pool_qty[mask & (self.pool_cid == cid)].astype(
                np.float64)
            try:
                m = float(self.sim.chem.mass(int(cid)))
            except Exception:
                m = 0.0
            mass[idx:idx + len(q)] = q * m
            idx += len(q)
        total = float(mass.sum())
        top = float(mass.max()) if len(mass) else 0.0
        per_cell = mask.sum(axis=1).astype(np.float64)
        return dict(n_lumps=int(mask.sum()),
                    lumps_per_cell=float(per_cell.mean()),
                    frac_cells_full=float((per_cell >= self.K).mean()),
                    lump_qty_p50=float(np.median(qty)) if len(qty) else 0.0,
                    lump_qty_p90=float(np.percentile(qty, 90))
                    if len(qty) else 0.0,
                    lump_qty_max=float(qty.max()) if len(qty) else 0.0,
                    mass_total=float(total),
                    mass_top_share=top / total if total > 0 else 0.0,
                    evictions=int(self.evictions),
                    evicted_mass=float(self.evicted_mass),
                    last_evicted_cid=int(self.last_evicted_cid),
                    last_evicted_qty=float(self.last_evicted_qty))

    def state_dict(self):
        return dict(pool_cid=self.pool_cid.copy(),
                    pool_qty=self.pool_qty.copy(),
                    T_cell=self.T_cell.copy(),
                    U=getattr(self, "U", self.T_cell * float(self.heat_cap)).copy(),
                    atm_atoms=self._atm_atoms.copy(),
                    atm_H=float(getattr(self, "_atm_H", 0.0)),
                    ox_cid=self.ox_cid,
                    fire_rxns=dict(self.fire_rxns),
                    fire_lists={int(k): list(v) for k, v in getattr(self, "fire_lists", {}).items()},
                    fire_events=self.fire_events,
                    burned_mass=self.burned_mass,
                    merged_mass=self.merged_mass,
                    mineralized_mass=self.mineralized_mass,
                    heats=self.heats,
                    takes=int(getattr(self, "takes", 0)),
                    puts=int(getattr(self, "puts", 0)),
                    heats_no_fuel=self.heats_no_fuel,
                    fire_no_fuel=self.fire_no_fuel,
                    fire_no_oxidiser=self.fire_no_oxidiser,
                    fire_below_barrier=self.fire_below_barrier,
                    evictions=self.evictions,
                    evicted_mass=self.evicted_mass,
                    last_evicted_cid=self.last_evicted_cid,
                    last_evicted_qty=self.last_evicted_qty,
                    searched=sorted(self._searched),
                    ignitions=self.ignitions,
                    trash_seen=self.trash_seen,
                    learning_updates=self.learning_updates,
                    burned_mark=self._burned_mark.copy(),
                    pending=dict(self.pending),
                    expired=self.expired,
                    ignited=sorted(self._ignited),
                    seeded=self._seeded,
                    exported_heat=float(getattr(self, "_exported_heat", 0.0)),
                    bath_exchange=float(getattr(self, "_bath_exchange", 0.0)),
                    boundary_input=float(getattr(self, "_boundary_input", 0.0)),
                    rng_state=self.rng.bit_generator.state,
                    sensor_rng_state=self.sensor_rng.bit_generator.state,
                    honest_sensing=bool(getattr(self, "honest_sensing", False)),
                    censored=int(getattr(self, "censored", 0)),
                    ambiguous=int(getattr(self, "ambiguous", 0)),
                    heat_capacity=getattr(self, "heat_capacity_mode", "constant"),
                    K=self.K, ignition_T=self.ignition_T,
                    tolerable_T=self.tolerable_T, heat_cap=self.heat_cap,
                    cooling_rate=self.cooling_rate,
                    diffusion_rate=self.diffusion_rate,
                    exploration=self.exploration,
                    heat_cost=self.heat_cost, burn_cap=self.burn_cap,
                    ox_per_tick=self.ox_per_tick,
                    exchange_fire=bool(self.exchange_fire),
                     kinetics=getattr(self, "kinetics_mode", "threshold"),
                     U_lump=(np.asarray(getattr(self, "U_lump", None),
                                        dtype=np.float64).copy()
                             if getattr(self, "U_lump", None) is not None
                             else None))

    def load_state_dict(self, d):
        self.pool_cid = np.array(d["pool_cid"], dtype=np.int32).copy()
        _kin = str(d.get("kinetics", getattr(self, "kinetics_mode", "threshold")))
        _qdt = np.float64 if _kin == "unified" else np.float32
        self.pool_qty = np.array(d["pool_qty"], dtype=_qdt).copy()
        self.T_cell = np.array(d["T_cell"], dtype=np.float64).copy()
        self._atm_atoms = np.array(d["atm_atoms"], dtype=np.float64).copy()
        self._atm_H = float(d.get("atm_H", 0.0))
        self.U = np.array(d.get("U", self.T_cell * float(getattr(self, "heat_cap", 6.0))),
                          dtype=np.float64).copy()
        self._exported_heat = float(d.get("exported_heat", 0.0))
        self._bath_exchange = float(d.get("bath_exchange", 0.0))
        self._boundary_input = float(d.get("boundary_input", 0.0))
        self.formation = (getattr(self.sim, "thermodynamics", "legacy") == "formation")
        if "fire_lists" in d:
            try:
                self.fire_lists = {int(k): list(v) for k, v in dict(d["fire_lists"]).items()}
            except Exception:
                self.fire_lists = {}
        else:
            self.fire_lists = {}
        self.ox_cid = int(d["ox_cid"])
        self.fire_rxns = dict(d.get("fire_rxns", {}))
        for k in ("fire_events", "heats", "heats_no_fuel", "fire_no_fuel",
                  "fire_no_oxidiser", "fire_below_barrier", "ignitions",
                  "trash_seen", "learning_updates", "expired", "evictions",
                  "censored", "ambiguous", "takes", "puts"):
            setattr(self, k, int(d.get(k, 0)))
        for k in ("burned_mass", "merged_mass", "mineralized_mass",
                  "evicted_mass", "last_evicted_qty"):
            setattr(self, k, float(d.get(k, 0.0)))
        self.last_evicted_cid = int(d.get("last_evicted_cid", -1))
        self._searched = set(int(c) for c in d.get("searched", []))
        self._burned_mark = np.array(
            d.get("burned_mark", np.zeros(self.C))).copy()
        self.pending = dict(d.get("pending", {}))
        self._ignited = set(int(c) for c in d.get("ignited", []))
        self._seeded = bool(d.get("seeded", True))
        self.C = int(self.pool_cid.shape[0])
        self.exchange_fire = bool(d.get("exchange_fire", getattr(self, "exchange_fire", False)))
        for k in ("K", "ignition_T", "tolerable_T", "heat_cap",
                  "cooling_rate", "diffusion_rate", "exploration",
                  "heat_cost", "burn_cap", "ox_per_tick"):
            if k in d:
                setattr(self, k, d[k])
        try:
            self.rng.bit_generator.state = d["rng_state"]
        except Exception:
            pass
        try:
            if "sensor_rng_state" in d:
                self.sensor_rng.bit_generator.state = d["sensor_rng_state"]
        except Exception:
            pass
        self.honest_sensing = bool(d.get("honest_sensing", getattr(self, "honest_sensing", False)))
        self.heat_capacity_mode = str(d.get("heat_capacity", getattr(self, "heat_capacity_mode", "constant")))
        if self.heat_capacity_mode not in ("constant", "composition"):
            self.heat_capacity_mode = "constant"
        self.kinetics_mode = str(d.get("kinetics", getattr(self, "kinetics_mode", "threshold")))
        if self.kinetics_mode not in ("threshold", "unified"):
            self.kinetics_mode = "threshold"
        ul = d.get("U_lump", None)
        if ul is not None:
            try:
                ul = np.array(ul, dtype=np.float64).copy()
            except Exception:
                ul = None
        if ul is None or ul.shape != (self.C, self.K):
            ul = np.zeros((self.C, self.K), dtype=np.float64)
        self.U_lump = ul
        self._C = None
        self._evict_move = None
        if self._composition_active():
            self._refresh_C()
        self._atom_cache = {}


def eco_slots(sim):
    try:
        return int(sim.eco.waste_cid.shape[1])
    except Exception:
        return 4


def enable_pool(sim, **kwargs):
    """Script-owned opt-in; idempotent. Registers seeded mass in the ledger
    so the pre-existing planet parcels do not read as drift."""
    for layer in sim.layers:
        if isinstance(layer, PoolLayer):
            return layer
    if getattr(sim, "thermodynamics", "legacy") == "formation":
        for layer in sim.layers:
            try:
                if layer.cell_temperature(np.array([0])) is not None:
                    raise ValueError("formation thermodynamics rejects a second temperature owner")
            except ValueError:
                raise
            except Exception:
                continue
    layer = PoolLayer(sim, **kwargs)
    sim.layers.append(layer)
    layer.on_init()
    sim._mass_initial += layer.mass_total()
    if getattr(sim, "thermodynamics", "legacy") == "formation":
        try:
            sim._initial_chemical += layer.pool_H_total() + float(getattr(layer, "_atm_H", 0.0))
        except Exception:
            pass
        try:
            U0 = float(np.asarray(layer.U, dtype=np.float64).sum())
        except Exception:
            U0 = 0.0
        try:
            # unified kinetics: lump heat is stored energy too.
            ul = getattr(layer, "U_lump", None)
            if ul is not None:
                U0 += float(np.asarray(ul, dtype=np.float64).sum())
        except Exception:
            pass
        sim._initial_U = float(getattr(sim, "_initial_U", 0.0)) + U0
        try:
            sim.chem.ox_cid = int(layer.ox_cid)
        except Exception:
            pass
    return layer
