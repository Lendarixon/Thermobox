# P1: Producers replace the homodimer/Lotka-Volterra food system

Status: world side implemented, verified and tested (see §8 for two
out-of-scope blockers that gate the survival/trade gates: a frozen-chooser
first-bite deadlock proven below, and geography genesis supply).

## 1. What changed (files)

- NEW `thermobox/producers.py` — oxygenic primary production, food search,
  per-cell producer step, planet wiring. Only new file with new physics.
- `thermobox/chem.py` — one helper only: `Chem._aerobic_oxidation` plus its
  hook in `contact_routes`. Dormant unless the designated oxidant is O=O
  (producer-oxygenated worlds); legacy paths and single-bond-oxidant worlds
  are bit-identical (energy hashes match exactly, §7).
- `thermobox/ecology.py` — three opt-in attributes (`producer_mode`,
  `producer`, `_producer_T/_insol/_Ea`) plus a dispatch line in `_biology`
  and `_biology_producers`. Legacy and non-producer formation paths
  untouched (formation bitwise-reference suite passes 20/20).
- `thermobox/sim.py` — food selection in `Sim.__init__` (formation+body only:
  O2 oxidant, derived food, C food-element, grazers zeroed) and one ecology
  wiring call (`producers.wire`) after layer init.
- NEW `tests/test_producers.py` — 10 tests, all pass.
- This report.

## 2. Formulas (no fitted constants, no lookup tables)

Food search over fixed small C/H/O(/N) graphs (formaldehyde through
C3H6O3), symbols resolved from data. For each candidate with C,H,O present:

- formation: `a CO2 + b H2O + c N2 -> k food + d O2`, smallest k in (1,2,4)
  with integer balance and d > 0; `dH_form = (k·H_food + d·H_O2 − …)/k > 0`
  required (uphill, paid from sunlight);
- oxidation: complete aerobic oxidation via the engine's own formation
  energies in an engine-validated balanced reaction;
  score = `−dG_comb / mass(food)`, maximized;
- edibility: engine activation `max(dG_comb, barrier)` ≤ 55·base_metab
  (minimum initial endowment; otherwise nobody could take a first bite).

Producer tick per cell, with `need` = inorganic atoms per food molecule:

```
photons  = budget_cell · insol / <hν>          (<hν> = 218 kJ/mol, §3)
g_light  = photons / (8 · nC)                  (8 photons per C, §3)
g        = min(g_light, budget/dH_form, min_e stock_e/need_e)
g       *= Arrhenius(T) · min(1, Liebig N/P/S factors)
paid     = g · dH_form  (from cell solar budget, never exceeding it)
export  += paid − dH_atoms · g                 (standard ledger rule)
stock   -= g · need;  bio += g;  O2 += g · d/k (waste/overflow store)
```

`Arrhenius(T) = exp(−Ea/(R·T) + Ea/R)`, the exact `planet_gen` form, with Ea
from the life-basis bond data. N/P/S enter only as Liebig availability
factors `stock/(stock + need)` with machinery needs from the body data file
(no consumed P/S sink is invented; atoms in food+O2 are debited exactly).
Litter turns bio over by the inherited `weathering_retention` stability law
(no new rate). The grazer pool is removed (residual recycled to stock).

## 3. Data sources (world data, class P)

| Quantity | Value | Source |
|---|---|---|
| Mean PAR photon `<hν>` | 218.0 kJ/mol (~550 nm, `E = hcN_A/λ`) | solar spectrum (ASTM G173); RT = 2.4790 kJ/mol from `real_elements.json` |
| Photons per fixed C | 8 (minimum, Z-scheme) | Emerson & Arnold 1932; Hill & Bendall 1960 |
| Machinery N/P/S per C | 0.230 / 0.02327 / 0.007493 | `body_chnops_v1.json` (Roels endpoints; dry-mass C50/P3/S1); cross-check Redfield 1934 (C:N:P 106:16:1) |
| Kinetic Ea | C self-bond/8, T-normalised | `planet_gen.kinetics_ea_kJ_per_mol` + `arrhenius_factor` (same form) |
| Bond enthalpies, valences, masses | real table | `real_elements.json` (Atkins/CRC) |
| Solvent H2O (O source for O2) | H2O entry | `solvents.json` (NIST/CRC) |
| Temperature/insolation fields | per-cell | geography `temperature_K` / `insol` (else T = 1) |
| Min endowment 55·base_metab | Sim initial-energy floor | `sim.py` `uniform(55, 85)` (world initial condition) |

## 4. Which compound wins (seeds 1–5)

Winner 5/5: **CH2O (formaldehyde, the carbohydrate CH2O unit)**.

| candidate | −dG_comb/mass | activation | affordable? | dH_form |
|---|---|---|---|---|
| C2H6O (ethanol) | 10.99 | 127.2 | no | 506.3 |
| C2H4O (acetaldehyde) | 9.26 | 204.8 | no | 408.0 |
| CH4O (methanol) | 8.15 | 131.3 | no | 261.2 |
| C3H6O3 (glyceraldehyde) | 5.81 | 131.6 | no | 523.6 |
| C2H4O2 (acetic acid) | 5.72 | 86.4 | no | 343.3 |
| **CH2O (winner)** | **5.43** | **41.2** | **yes** | **163.0** |
| C2H5NO2 (glycine) | 5.38 | 404.9 | no | 403.7 |
| CH3NO (formamide) | 4.96 | 224.4 | no | 223.4 |
| CH4N2O (urea) | 4.73 | 142.7 | no | 283.8 |
| CH2O2 (formic acid) | 2.13 | 49.7 | yes | 98.2 |

(Energies in RT per molecule; activation is the engine's required work for
the complete oxidation.) Reduced fuels hold more energy per mass but their
single-event activation exceeds every agent's endowment, so nobody could
ever start burning them; CH2O is the best yield anyone can afford. N2, F2,
O2 homodimers are gone: food is C/H/O, and the oxidant is O2.

## 5. Respiration: the O2/CO2 cycle

`Chem._aerobic_oxidation` adds `k food + q O2 -> kC CO2 + kH H2O + kN N2`
to `contact_routes` whenever the designated oxidant is O2. For CH2O:
`CH2O + O2 -> CO2 + H2O`, dG = −163.0, barrier 41.2, agent net +72.9 per
molecule after activation (verified by force-fed intake: +113.7 energy for
1.56 molecules, CO2/H2O compounds returned to the cell store).
Consumers assemble the O2 co-reactant from cell stock (commit 4cbcc74
mechanism, untouched); producer O2 returns through waste weathering, and
respiration products weather back the same way. N/P/S for bodies come from
food atoms where present plus elemental mineral harvest (unchanged paths);
regional stock differences now value them through the body model.

Cycle balance over 1000 ticks (small no-geography body worlds, seeds 1–5,
8 agents, 12×12; raw rows in logs/p8h_P1_cycle.log):

| seed | C fixed | O2 out | bio food | O2 stored | CO2 stored | H2O stored | trades |
|---|---|---|---|---|---|---|---|
| 1 | 685.3 | 685.3 | 606.0 | 480.8 | 0.0 | 0.0 | 0 |
| 2 | 653.2 | 653.2 | 629.1 | 418.2 | 0.0 | 0.0 | 1 |
| 3 | 584.5 | 584.5 | 716.1 | 355.6 | 0.0 | 0.0 | 0 |
| 4 | 650.5 | 650.5 | 826.1 | 458.2 | 0.0 | 0.0 | 0 |
| 5 | 556.5 | 556.5 | 789.2 | 368.9 | 0.0 | 0.0 | 0 |

C fixed ≈ 0.004–0.005 molecules/cell/tick, exactly the photon-cap
prediction (4.0 RT / 87.9 RT per photon / 8 photons per C, derated by
Liebig/Arrhenius). O2 out equals C fixed 1:1 (CH2O stoichiometry). Stored
O2 is the in-flight cycle inventory (waste + overflow, weathering back to
stock). CO2/H2O stores sit at ≈ 0 because the deadlocked consumers (§6/§8)
never respire — the return leg is verified separately by force-fed intake
(+113.7 energy for 1.56 CH2O with CO2/H2O compounds emitted to the cell).
Ledger over these runs: mass drift ≤ 8e−06, per-element relative error
≤ 2e−05, energy error ≤ 0.05 — inside every gate. The single seed-2 trade
is an elemental barter, not food-driven; no food-trade claim is made.

## 6. Population and trades (honest status + blockers)

- `body_trade_check.py --seeds 1,2,3 --ticks 1000 --size medium`:
  all three seeds `initialization_rejected` — map-scale inorganic C/N/P/S
  cannot cover 300 bodies locally (e.g. seed 3: total free N 0.66 vs 69
  requested; S ocean-locked). Small size and all ablations reject the same
  way (U geology scope: `world_geo.py`, reservoirs, genesis).
- Small no-geography worlds (8 agents, 1000 ticks, seeds 1–5): producers fix
  556–685 C and emit as much O2, bio climbs to 606–826, ledgers exact
  (mass drift ≤ 8e−06, energy err ≤ 0.05), but the population still goes
  extinct with **zero food intakes**: see §8. One elemental barter occurred
  on seed 2; otherwise trades are 0. No food-trade claim is made.

## 7. Verification (lead re-runs)

- `scripts/energy_hash.py` → `434939632baa13b3 / 20730d4f33874240 /
  dc20c557f783bbc0` — exact match.
- `scripts/accept.py --level hash` → `hash: match`.
- fast suite 124/124 (one transient failure observed once in an accept run;
  three consecutive clean reruns since).
- `tests/test_producers.py` 10/10; `tests/test_ecology.py`,
  `tests/test_ecology_formation_perf.py` (20/20 bitwise),
  `tests/test_ledger.py` pass.
- `tests/test_body.py`: 2 failures, both outside P1 scope (see §8):
  (a) `test_nutrient_census_is_uncensored_when_full` hardcodes a 2-atom
  census (`sum()==2`) — true only for homodimers; CH2O records 4 atoms
  with net < 0, i.e. the principle holds, the constant is stale;
  (b) `test_geography_body_ledger` fails at genesis (S shortage, §6/§8).
- Speed: producer step 0.5 ms on 48×48; full formation ecology step
  32 ms/tick (31 ticks/s); legacy energy-hash throughput unchanged
  (38–86 tps across seeds).

## 8. Hand-off: two blockers outside P1's files (evidence, not claims)

**B1. First-bite deadlock (chooser/sensing scope).** Body agents never eat
any compound food — old or new. Evidence: (i) 3000-tick small world: 57
intakes, all elemental-nutrient, zero food intakes, extinction;
(ii) F2/H2 old-world emulation: 0 F2 intakes in 300 ticks, extinction;
(iii) force-fed cargo (8 food/agent): 1 energy intake in 600 decisions.
Mechanism: `BodySnapshot` values only known routes; sensing records
confidence 0 for compounds, so food harvest/consumptionmu is ≈ 0 against
positive-mu elemental options forever (bodies stay in deficit without food
energy, so competitors never vanish). Fix needs chooser/sensing/intake
changes (U/lead scope): P1's files cannot value unknown goods without
inventing oracle knowledge, which the no-truth tests forbid.

**B2. Geography genesis supply (geology scope).** Seeds 1–8 (12×12, 8
agents) and medium seeds 1–3 (300 agents) all reject: no passable cell
holds one body (S/N/C/P/H locally absent though present map-wide, e.g.
S ocean-locked). Producer-independent (body-off stock identical). Needs
U's reservoir/genesis work (BODY_DESIGN §8).
