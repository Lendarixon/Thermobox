# Commit 4cbcc74 diff (formation feeding fix)
commit 4cbcc744d366c5bc0e3edb9d739e502a7d3d0ddb
Author: Thermobox <thermobox@local>
Date:   Fri Oct 30 02:42:36 2026 +0100

    Formation thermodynamics feeds agents without the pool (physics fixes in _consume_formation)
    
    1. Activation is paid per elementary event: the agent funds the first one, later events are funded by the
       energy earlier events released (Chem.react exothermic branch releases 0.7*(-dH) per event); only if one
       event's assimilated release cannot cover the next activation is the extent limited by free energy.
       Before: the barrier was prepaid for the whole meal (8 x 55 RT vs ~60 RT held) -> every meal refused,
       all agents starved by tick ~100 (measured, energy decider + real chemistry, seeds 1-3).
    2. Without the pool layer, co-reactants (oxidant) are assembled from the cell's element stock (atoms
       debited, missing atoms limit the extent) instead of appearing from nowhere; the binding energy of that
       assembly (-H) leaves as heat. Mass conserved (drift -0.078 of 2.6e6, float32), energy balance err -0.026.
    Measured after (24x24, 300 agents, 300 ticks): alive 240/231/126, births 316/346/237 (seed 3 decline: violence).
    Tests: pool/sim/ledger/formation sets 59 passed; legacy and energy paths untouched.
    
    Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

diff --git a/thermobox/sim.py b/thermobox/sim.py
index b8c5cf0..2f763e7 100644
--- a/thermobox/sim.py
+++ b/thermobox/sim.py
@@ -1320,14 +1320,38 @@ class Sim:
                                       tuple(sorted(t[2].produces.items()))))
         _, dH_unit, rxn, n = downhill[0]
         extent_mol = min(qty, have) / n
-        # paid activation from agent free energy
-        need = required_work(dH_unit, float(rxn.barrier)) * extent_mol
+        # Paid activation from agent free energy. Activation is per elementary event: the agent
+        # must fund the first one; each later event is funded by the energy the previous events
+        # released (sequential processing within the tick). If one event's assimilated release
+        # does not cover the next event's activation, the extent is what free energy alone pays.
+        unit_work = required_work(dH_unit, float(rxn.barrier))
         free = float(self.a["energy"][i])
-        if free < need - 1e-9:
+        if free < unit_work - 1e-9:
             return
+        efficiency = min(0.95, 0.8 * self._trait("assim", genetics.trait(self.a["genome"][i], G_ASSIM), i))
+        # Chem.react, exothermic branch: the paid barrier leaves as heat, 0.7*(-dH) is released per event.
+        if unit_work > 0 and efficiency * 0.7 * (-dH_unit) < unit_work:
+            extent_mol = min(extent_mol, free / unit_work)
+        pool = self._pool_layer()
+        co_atoms = {}
+        if pool is None:
+            # No atmosphere layer: co-reactants are assembled from this cell's element stock
+            # (mass conserved); missing atoms limit the extent, none are created.
+            cell = self._cell(i)
+            for c, q in rxn.consumes.items():
+                if int(c) == cid:
+                    continue
+                atoms = np.bincount(self.chem.graph(int(c))[0], minlength=self.cfg.n_elements).astype(np.float64) * float(q)
+                co_atoms[int(c)] = atoms
+                need_e = atoms > 0
+                if need_e.any():
+                    extent_mol = min(extent_mol, float(np.min(self.eco.stock[cell][need_e] / atoms[need_e])))
+            if extent_mol <= 1e-12:
+                return
+        need = unit_work * extent_mol
         before = free
-        self.a["energy"][i] = np.float32(max(0.0, free - need))
-        paid_actual = before - float(self.a["energy"][i])
+        # May dip below zero only inside this transaction: the release added below repays it.
+        self.a["energy"][i] = np.float32(free - need)
         # remove reactants (carried cid; ox from atmosphere)
         removed = inv.remove(self.a, i, cid, n * extent_mol)
         if removed <= 0:
@@ -1353,7 +1377,11 @@ class Sim:
         self.a["energy"][i] = np.float32(float(self.a["energy"][i]) + gain)
         rest = (released - gain) + heat
         # consumed co-reactants from the atmosphere (ox): debit pool balances
-        pool = self._pool_layer()
+        for c, atoms in co_atoms.items():
+            # Element stock is the H=0 reference: assembling the co-reactant from it released
+            # -H(c) beyond what react() accounted for; it leaves as heat.
+            self.eco.stock[self._cell(i)] -= (atoms * extent).astype(self.eco.stock.dtype)
+            self.energy_heat += -float(self.chem.formation_energy(int(c))) * float(rxn.consumes[c]) * extent
         for c, q in rxn.consumes.items():
             if int(c) == cid:
                 continue

# Chem.react (thermobox/chem.py) excerpt
    def react(self, reactants: dict, rxn, energy_in: float, catalyst: int | None = None, T: float | None = None) -> ReactionResult:
        """Validate before executing; input inventories are never mutated.

        Product formation energies account for stored energy. Thus
        released + heat = energy_in + E(reactants) - E(products).
        Exothermic reactions dissipate the paid barrier plus 30% of -dG.
        Forced endothermic reactions dissipate up to the barrier from surplus.
        """
        failed = ReactionResult(False, {}, {}, 0.0, 0.0)
        if not np.isfinite(energy_in) or energy_in < 0:
            return failed
        try:
            if not np.array_equal(self._counts(rxn.consumes), self._counts(rxn.produces)):
                return failed
            if any(not np.isfinite(reactants.get(c, 0)) or reactants.get(c, 0) < q
                   for c, q in rxn.consumes.items()):
                return failed
            dh = (sum(self.formation_energy(c) * q for c, q in rxn.produces.items())
                  - sum(self.formation_energy(c) * q for c, q in rxn.consumes.items()))
            if not isfinite(rxn.barrier) or rxn.barrier < 0:
                return failed
            barrier = float(rxn.barrier)
            if catalyst is not None and catalyst in rxn.catalysts:
                self._cid(catalyst)
                barrier *= 0.5
            is_phys = getattr(self, "physics", False)
            if not is_phys:
                dg = dh
                # Scalar form of the same asymmetric NumPy tolerance. Avoid the
                # array-dispatch cost on every physical reaction validation.
                if (not isfinite(rxn.dG) or not isfinite(dg)
                        or abs(dg - rxn.dG) > 1e-12 + 1e-12 * abs(rxn.dG)):
                    return failed
            else:
                if not isfinite(rxn.dG) or not isfinite(dh):
                    return failed
                from .physics.thermo import entropy_change, gibbs
                n_before = sum(rxn.consumes.values())
                n_after = sum(rxn.produces.values())
                n_atoms = sum(len(self.graph(c)[0]) * q for c, q in rxn.consumes.items())
                dS = entropy_change(n_before, n_after, n_atoms)
                temp = float(self.temperature if T is None else T)
                if not isfinite(temp) or temp <= 1e-12:
                    return failed
                dg_curr = float(gibbs(dh, dS, temp))
                dg_default = float(gibbs(dh, dS, self.temperature))
                tol = 1e-5 + 1e-5 * max(abs(rxn.dG), abs(dg_curr))
                if not (abs(dg_curr - rxn.dG) <= tol or abs(dg_default - rxn.dG) <= tol):
                    return failed
        except (ValueError, TypeError, OverflowError):
            return failed
        delta_e = dh
        if delta_e < 0:
            if energy_in < barrier:
                return failed
            heat = barrier + 0.3 * (-delta_e)
        else:
            if energy_in < delta_e:
                return failed
            heat = min(barrier, energy_in - delta_e)
        released = max(0.0, float(energy_in - delta_e - heat))
        for cid in set(rxn.consumes).union(rxn.produces):
            self._record_use(cid)
        return ReactionResult(True, dict(rxn.produces), dict(rxn.consumes), released, float(heat))

# energy.required_work
def required_work(dH: float, barrier: float) -> float:
    """Nonnegative work required per full extent (conservative for both signs)."""
    try:
        return max(float(dH), float(barrier), 0.0)
    except Exception:
        return 0.0
