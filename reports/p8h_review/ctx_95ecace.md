# Lead changes in commit 95ecace (Thermobox)
## sim.py turnover helper and its call sites
55-         # Reject the maximum demand of the actual initial cohort, including toxins.
56-         demand = self._body_work_batch(alive)
57--        fractions = self.body_k_turn * demand / (self.body_k_maint * (births @ self.body_mass))
58:+        fractions = self._body_turn_fractions(demand, births)
59-         if np.any(fractions >= 1):
60-             raise ValueError('body physiological step fraction must be less than one')
61-         self.eco.stock[:] = stocks
62-@@ -549,6 +560,9 @@ class Sim:
63-         if not any(r['net'] > 0 for r in self._body_routes(self.food_cid)):
64-             raise ValueError('unsupported body chemistry: no positive net homodimer/contact cycle after activation')
65-         self._body_refresh(alive)
66-+        if getattr(self.cfg, 'established_population', False):
67-+            for i in alive:
68-+                self._seed_body_history(int(i))
69-         self._mass_initial, self._influx_initial = self._mass_total(), self.eco.influx_total
70-         self._body_initial_elements = self._element_total()
--
73-         self.body_phi[indices] = np.minimum(1, ratios.min(axis=1))
74-         self.body_limiting[indices] = ratios.argmin(axis=1)
75- 
76:+    def _body_turn_fractions(self, demand, ref):
77-+        """Per-tick turnover fraction. SI worlds have a physical tick (24 ticks = 1 day), so turnover is the
78-+        measured rate times hours per tick, independent of how much energy the organism burns. Lab (non-SI)
79-+        worlds keep the B1 demand-derived physiological clock."""
80-+        if getattr(self.eco, 'physical_units', False):
81-+            hours = 24.0 / float(self.cfg.ticks_per_day)
82-+            return np.full(np.shape(demand), self.body_k_turn * hours, dtype=np.float64)
83-+        return self.body_k_turn * demand / (self.body_k_maint * (ref @ self.body_mass))
84-+
85-     def _body_upkeep(self, alive, demand):
86-         """Batch mandatory E-vector turnover, with one indexed stock emission."""
87-         ref = self.a['body_birth'][alive]
88--        fractions = self.body_k_turn * demand / (self.body_k_maint * (ref @ self.body_mass))
89:+        fractions = self._body_turn_fractions(demand, ref)
90-         if np.any(fractions >= 1):
91-             raise ValueError('body physiological step fraction must be less than one')
92-         loss = np.minimum(self.a['body'][alive], ref * fractions[:, None])
93-@@ -640,9 +663,11 @@ class Sim:
94-             slot = int(empty[0]) if empty.size else int(np.argmin(a['body_m_stamp'][i]))
95-             for field in ('body_m_net', 'body_m_work', 'body_m_conf'):
96-                 a[field][i, slot] = 0
97-+            a['body_m_recipe'][i, slot] = -1
98-         a['body_m_cid'][i, slot] = cid
99-         a['body_m_atoms'][i, slot] = self._body_atoms(cid)
100-         if net is not None:
101-+            a['body_m_recipe'][i, slot] = -1
--
196-                   + .1 * self.eco.toxicity(cell) * (1-float(genome[G_TOXRES])/255))
197-                   + .002 * max(0, energy-80*self.cfg.base_metab))
198--        if self.body_k_turn * demand / (self.body_k_maint * float(birth @ self.body_mass)) >= 1:
199:+        if float(np.max(self._body_turn_fractions(np.array([demand]), birth[None, :]))) >= 1:
200-             raise ValueError('player physiological step fraction must be less than one')
201-         new_id = int(a['id'].max()) + 1
202-         for k in (*AGENT_FIELDS, *BODY_FIELDS):
203--            a[k][i] = -1 if k in ('inv_cid', 'parent', 'attacked_by', 'm_src', 'body_m_cid') else 0
204-+            a[k][i] = -1 if k in ('inv_cid', 'parent', 'attacked_by', 'm_src', 'body_m_cid', 'body_m_recipe') else 0
205-         a['alive'][i] = a['is_player'][i] = True
206-         a['id'][i], a['born'][i], a['health'][i], a['energy'][i] = new_id, self.tick, 1, energy
207-         a['genome'][i], a['x'][i], a['y'][i] = genome, x, y
208-@@ -2766,6 +2838,8 @@ class Sim:
209-         self.body_step_work[i], self.body_move_work[i] = 0, getattr(self, 'body_walk_work', .1 * self.cfg.base_metab)
210-         self._body_refresh(np.array([i]))
211-         self.player = i

## worldgen.py founders
commit 95ecace1b158ddb29e1350a50be7d7e83e6dbda9
Author: Thermobox <thermobox@local>
Date:   Fri Oct 30 05:41:49 2026 +0100

    I (Codex, cut by usage limit) + lead: the consistent world is the DEFAULT game world
    
    Codex I: worldgen default = formation thermodynamics + CHNOPS bodies + producers + geography + real chemistry;
    established population carries one real intake memory (same path as real intake; no truth in the chooser);
    molecular-event food activation (SI) -> food C2H6O; ETA_CAPTURE removed; physical capacity bound
    (~70 million human-scale organisms on a 48x48 km patch - not allocatable).
    Lead: (1) declared founding cohort per size (initial condition bounded by this computer, capped by capacity;
    capacity kept in cfg.capacity_info); (2) PHYSICS FIX: in SI worlds turnover per tick = measured rate x hours per
    tick; it was derived from metabolic demand incl. the legacy '.002*(E-80)' wealth term -> body atoms drained ~70x
    too fast -> 275/300 died of sulfur deficiency by tick 48. After: 300 alive over 300 ticks, ~190 trades/1000 ticks.
    Tests 157 pass (worldgen test updated to the founders contract), fast 124/0, legacy and energy hashes unchanged.
    play_accept 2x300 on the new default: OK, 5.5-6 ticks/s (target 12 not yet met).
    
    Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

diff --git a/thermobox/worldgen.py b/thermobox/worldgen.py
index 8b726f9..b2b6801 100644
--- a/thermobox/worldgen.py
+++ b/thermobox/worldgen.py
@@ -1,51 +1,15 @@
-"""Seeded world generator: world config + carrying-capacity agent count.
-
-Default physics (the game): decider="energy", chem_elements="real",
-chem_canonical="fast", n_elements=9, geography=True.
-
-Agent count follows from the energy flux the ecology can deliver as food
-and the metabolic cost of an average agent (owner's rule: one consistent
-physical system, no tuned headcount)::
-
-    per-cell plant growth cap (molecules/tick, zero toxic load):
-        g = 0.32 * sunlight / exergy            # ecology.py: _biology
-    world food-molecule flux:
-        F = n_hab * g
-    usable food-energy flux (assimilation):
-        E = F * exergy * assim_eff              # exergy cancels out
-    per-agent maintenance cost (gene-neutral):
-        C = base_metab * (0.7 + 0.6 * g_metab) + gene_cost(neutral)
-    raw headcount  N_raw = E / C
-    predicted      N = round(ETA_CAPTURE * N_raw)
-
-ETA_CAPTURE = 0.18 is not hand-picked: it is the mean measured capture
-efficiency (alive at t=500 / N_raw) over seeds 1-5 on the 48x48 geography
-configuration, starting each run at 1500 agents (calibration 2026-10-30:
-etas 0.1927, 0.1682, 0.1831, 0.1846, 0.1722). It absorbs everything the
-flux upper bound ignores: grazer interception (Lotka-Volterra 0.6
-conversion / 0.025 mortality), toxic-load derating 1/(1+0.025*load),
-foraging shortfall (15-way action choice with Gumbel noise, decide every
-4th tick), movement, spoilage, reproduction overhead. Validation (start at
-N, alive at t=1000) is reported in reports/p8h_A1_worldgen.md.
-Re-measured 2026-10-30 under continuous-zone physics (productivity =
-insolation x liquid-availability x Arrhenius kinetics, normalised): raw
-headcount N_raw is unchanged in form (n_hab x 0.32 x sunlight x assim / C)
-and N-start runs give alive/N_raw = 0.15-0.19 at t=500-1500 (raw Sim) and
-0.13-0.15 at t=800 in interactive play with a harvesting player; see
-reports/p8h_W_planet.md. ETA_CAPTURE = 0.18 is retained: it predicts the
-unharvested carrying capacity, and starting there the population is
-viable (births ~= deaths, never extinct, never capped).
-A first-principles derivation would replace ETA_CAPTURE by the product of
-the named loss factors (0.6 grazer conversion, 1/(1+0.025*load) toxicity,
-foraging interception probability, decision duty cycle); ETA_CAPTURE is
-their measured joint value.
+"""Consistent generated worlds and physical resource bounds.
+
+Photon fixation, actual intake work/return, body maintenance and finite
+CHNOPS inventories replace the former fitted capture efficiency. These are
+resource bounds, not a calibrated prediction of foraging or equilibrium.
 """
 
 from __future__ import annotations
 
 import numpy as np
 
-from .contracts import G_ASSIM, WorldConfig
+from .contracts import G_METAB, WorldConfig
 
 SIZES: dict[str, tuple[int, int]] = {
     "small": (32, 32),
@@ -53,12 +17,13 @@ SIZES: dict[str, tuple[int, int]] = {
     "large": (64, 64),
 }
 
-NEUTRAL_BYTE = 128  # gene-neutral genome byte; trait ~= range midpoint
-
-# Mean measured capture efficiency, seeds 1-5, medium geography world
-# (alive@t500 from 1500-start runs divided by the raw flux headcount).
-ETA_CAPTURE = 0.18
+# Founding cohort per map size: a declared INITIAL CONDITION bounded by this computer (like the map size),
+# not a fit. The physical capacity (carrying_capacity) of a 1-km-cell planet patch is tens of millions of
+# human-scale organisms; the founders start far below it and grow only by physical fission.
+FOUNDERS: dict[str, int] = {"small": 100, "medium": 300, "large": 600}
+MAX_AGENTS_PER_FOUNDER = 8
 
+NEUTRAL_BYTE = 128  # gene-neutral genome byte; trait ~= range midpoint
 
 def _neutral_row() -> np.ndarray:
     return np.full(16, NEUTRAL_BYTE, dtype=np.uint8)
@@ -72,73 +37,67 @@ def base_config(seed: int, size: str = "medium") -> WorldConfig:
     return WorldConfig(
         seed=seed, width=width, height=height, n_elements=9,
         decider="energy", chem_elements="real", chem_canonical="fast",
-        geography=True, n_agents=0, max_agents=1,
+        geography=True, body_model="chnops_v1", thermodynamics="formation",
+        established_population=True, n_agents=0, max_agents=1,
     )
 
 
 def carrying_capacity(cfg: WorldConfig) -> dict:
-    """Predict agents for cfg's world; returns predicted count and factors.
-
-    Builds a throw-away Sim (n_agents=0) so habitability, food exergy and
-    sunlight are read from the same code paths the simulation uses. The
-    probe build is deterministic for a given cfg.
+    """Physical upper bound, without a fitted foraging/capture coefficient.
+
+    Predicts full resource capture. Realized equilibrium must be measured;
+    this function cannot infer private decisions or future nutrient recycling.
