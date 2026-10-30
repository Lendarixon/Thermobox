# R: independent final review

- Run: `thermobox-playable-8h-20261030`; HEAD `9844a85046b7f837dc222d9bc59df596643e609b`.
- Compared `9004acc..HEAD -- thermobox play.py ui scripts`, concentrating on the requested files.
- Verdict: **changes required**. Negative physical stocks, nonconservative SI stores and broken player paths remain.
- Read-only code review; this report is the only file written. The pre-existing Gemini review was not read.
- Project venv failed with `No Python at`. Used `C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`, with project root and `venv\Lib\site-packages` on PYTHONPATH, `-B` and UTF-8 output.

## Ranked correctness findings

### R1 [P1] Temperature multiplication invalidates the material and photon hard caps
`thermobox/producers.py:365-380`, committed at `:428-430`.
The code first limits production by photons and stock, then multiplies by Arrhenius(T).
At T > 298.15 K that factor exceeds one. Only the solar-energy cap is reapplied;
the consumed-element caps and photon count are not. Warm, depleted cells can therefore acquire negative stocks.
Verified on the actual SI producer selected for seed 1 (C2H6O): set all stocks to 1000,
carbon to 0.0001 parcel/cell, budget to 10000, insolation to 1 and T to 310/298.15.
The carbon cap is 0.00005 food parcels; `fixation_rate` returns 0.0000977415311.
After `producers.step`, carbon is **-0.0000954830612**. Subsequent calculations now receive invalid physical state.
Apply kinetics before all hard feasibility limits, or reapply every limit afterward.

### R2 [P1] Producer writes silently downcast the finite SI world to float32
`thermobox/producers.py:413`, `:430-431`, `:445-446`, `:463-479`.
Geography explicitly creates float64 SI stock/bio/waste (`thermobox/world_geo.py:349-355`),
but production, litter and compound placement still explicitly round through float32.
This changes even untouched reservoir elements and can erase transfers smaller than a large reservoir's float32 ULP.
Verified with seed 1, 12x12, one body agent: set solar budget to zero and call `producers.step` once.
Despite zero fixation, the independent element census changes by H **+8854.4954834**, O **-1480.4187317**,
N **-52.1528702**, C **-0.1143865** parcels, among other changes. These are internal changes, with no boundary flux.
Use the physical store's precision and reconcile actual stored deltas; a relative error against the huge initial reservoir conceals this.

### R3 [P1] Body player skips starter-rule initialization
`thermobox/sim.py:2899-2901`, `:2927-2935`, `:2939-2990`; `ui/game.py:273-278`.
`add_player()` returns through `_add_body_player()` before the legacy initializer installs rules.
The body initializer never installs them. The UI nevertheless announces that eat/seek/rest rules are active.
Verified through `play.build_game(... ['--size','small','--agents','2'])`: `player_rules == []`, autopilot False.
A separate 12x12 Game driven for eight ticks leaves the player's last action REST (12) and inventory empty.
The unattended player rests until death/succession unless the user creates rules or enables autopilot.
Initialize the declared starter behavior on the body path and test that the original player actually eats.

### R4 [P1] A dimension override replaces the bounded founders with millions of agents
`play.py:43-46`; compare `thermobox/worldgen.py:147-159`.
Without `--agents`, specifying width or height uses the full physical capacity as the founding population,
undoing the deliberately bounded 100/300/600 founders and allocating four times that capacity in slots.
Verified by the allocation-free capacity preview for seed 1, 12x12: predicted **4,360,553** agents,
**17,442,212** slots, **77.16 GiB** for agent arrays alone. No huge allocation was attempted.
Thus `play.py --width 12 --height 12` can fail its RAM preflight on this 32 GiB machine;
if preflight permits it elsewhere, initialization remains enormously larger than the default cohort.
Retain the founder policy when recomputing capacity for custom dimensions.

### R5 [P2] Latitude insolation is counted twice in the photon supply
`thermobox/world_geo.py:369-372`, `thermobox/ecology.py:375-381`, `thermobox/producers.py:363-365`.
The opened solar budget already includes `solar_factor == insol`. Fixation multiplies it by `insol` again.
Verified at reference T with abundant stock, an already-local budget of 100 and insol=1.2:
production / (budget / photon_RT / (8*nC)) = **1.1999999999994482**.
This exceeds the module's own minimum-photon bound even before the temperature problem in R1.
Use the local solar budget once for photon counting.

### R6 [P2] Manual trade menu sends a schema the energy market ignores
`ui/game.py:538-547`; `thermobox/sim.py:2374-2383`.
The menu emits `{act: A_OFFER, give: (cid, qty), want: cid}`. The energy/body clearing path
only admits offers with `give_cid` and then requires give_qty/want_cid/want_qty.
Verified by invoking the actual menu callbacks after adding carried S and P:
the queued action was `{'act': 4, 'give': (0, 1.0), 'want': 1}`; clearing returned no trades.
Such a manual offer is excluded before any partner or surplus evaluation, regardless of its economic merits.
The same mismatch affects rules created through that menu. Provide a compatible explicit quote/response path.

### R7 [P2] Intake credits ideal amounts after float32 inventory has removed a different amount
`thermobox/sim.py:914-927`; underlying `thermobox/inventory.py:35-44`.
The body transaction trusts `inv.remove`'s requested/returned amount; it does not measure the actual stored delta.
`inv_qty` remains float32. A sufficiently small affordable intake rounds the inventory subtraction to zero,
while float64 body/stock products and assembly work are still committed.
Verified with one carried P parcel, deficient body P, energy=1e-8 and requested P=0.1:
inventory loss **0**, body P gain **1.890012976e-9** parcels. The stored energy was also slightly negative
(-1.65436e-24) after cancellation. This is small numerically but directly violates exact transaction conservation.
Quantize the extent against actual inventory storage, or use compatible physical precision throughout.

## Cache/performance findings and gate gaps

### R8 [P2] Retention cache can remain stale after chemistry changes
`thermobox/ecology.py:515-527`; `thermobox/chem.py:398-404`, `:406-437`.
The ecology cache checks `_property_signature`, but that signature is refreshed only by `Chem.properties()`.
A cache hit avoids that call, so direct parameter edits or `Chem.fit()` need not invalidate retention.
Verified in seed-1 legacy Sim, food cid: warm retention twice, then zero every `chem.prop_params` array.
Cached retention remains **0.9993144689317569**; the uncached current result is **0.9991337087804185**.
Calling another property reader changes when the cache notices the edit: results depend on access history.
Static-chemistry world hashes cannot cover this. Validate a current chemistry revision before a hit.

### R9 [P2] Overflow grouping consumes iterator inputs before reactions run
`thermobox/ecology.py:784-799`.
For explicit `cells`, `wanted = set(seq)` exhausts a generator/iterator, then `for cell in seq` does nothing.
Verified with a stocked cell and a counting `candidate_reactions` observer:
`_react_waste_formation([0])` invokes reaction search once; `_react_waste_formation(iter([0]))` invokes it zero times.
The normal caller supplies range and the differential repeated-cell test supplies a list, so both miss it.
Materialize once or preserve single-pass iteration without consuming the processing sequence.

### R10 [P2] Acceptance/fingerprint checks do not establish complete state preservation
`scripts/play_accept.py:34-41`, `:68-92`; `scripts/energy_hash.py:30-34`; `scripts/world_hash.py:20-25`.
`play_accept.state_hash` includes only AGENT_FIELDS and eco.stock: no body arrays/memories, bio,
waste/overflow, RNG state, producer parameters or solar/heat state. Verified: adding 1 to body[0,0]
leaves that hash unchanged. The check also compares immediately after load, not a matched continuation.
`energy_hash` independently sorts every flattened array, hiding permutations and cross-field associations,
and excludes BODY_FIELDS. `world_hash` includes body arrays but still omits waste/overflow and RNG/energy state.
These are partial fingerprints; passing them cannot rule out conservation or continuation regressions there.
Population saturation is checked only at the end, and a live successor satisfies the player check;
neither original-player starvation (R3) nor an earlier population-cap hit necessarily fails acceptance.

## Truth boundary

No new direct ecology/chemistry/private-partner-physiology read was confirmed in the body chooser's valuation.
`BodySnapshot` uses own arrays/remembered recipe ids; `choose_body` obtains partner cargo through the explicit
`_sense_trade_partners` adapter. The existing poisoned-world/private-body test passed.
This is bounded evidence, not a proof over every action or legacy layer.

There is a separate **oracle-derived initial-condition convention**: default worldgen enables
`established_population` (`thermobox/worldgen.py:40-41`). `sim.py:951-962` chooses the true best-net intake
route and records a fictitious inherited past meal without a physical trial. Every founder receives that
correct route (attenuated confidence). It is explicitly labeled initialization, rather than a demonstrated
runtime chooser leak, but it cannot support a claim that all useful knowledge emerged from interactions.

## Convention inventory relevant to tonight's additions

These are model/search/initial-condition choices, not derivations from cited physical laws.
Some are openly documented rather than hidden; documenting them does not satisfy the owner's no-conventions rule.

| Location | Choice / consequence |
|---|---|
| `planet_gen.py:107-112` | Six uniform parameter ranges; Earth reference citations do not derive these distributions or endpoints. |
| `planet_gen.py:125-127` | Insolation approximation coefficients 0.62, 0.10 and floor 0.15; not derived annual orbital integration. |
| `planet_gen.py:219`, `:242` | Life score weights 1/25 and 1/4; residual activation barrier = self-bond energy / 8. No quantitative derivation of those factors. |
| `planet_gen.py:303-307` | Drainage gain 2.5 and water-availability weights 0.30/0.55/0.15/+0.10 affect physical water inventory. |
| `world_geo.py:67-68` | Slope gain 8; mafic mixture 0.9*height + 0.6*slope - 0.25. Geological composition mapping is heuristic. |
| `producers.py:146-183`, `:236-245` | Fixed ten-molecule candidate catalogue and small-integer search bounds; maximum combustion-energy/mass selects the universal food. A selected catalogue, not emergent producer chemistry. |
| `producers.py:302-309`, `:373-378` | N/P/S per-food machinery ratios become stock/(stock+ratio) saturation constants without machinery mass, concentration or a kinetic derivation. |
| `sim.py:959-962`, `:992-996` | Optimal synthetic founder history; inherited confidence multiplied by 0.6. |
| `body.py:39-48`, `:67-69` | Functional fraction=min(body/birth), adult target=2*birth and equal fission. These are explicit organism closures, not mechanics of tissue. |
| `sim.py:2750-2758` | WHO life expectancy used as Weibull scale with inherited shape 6 and gene multiplier 0.6+gene; life expectancy does not derive this hazard. The data file acknowledges the convention. |
| `worldgen.py:23-24`, `:155-159` | 100/300/600 founders and eight slots/founder. Declared computational initial condition/cap, not physical capacity. |
| `decide_energy.py:985-996`, `sim.py:2357`, `:2477` | New body trading reuses 8-parcel caps, 1/4,1/2,1 quote grid and one successful trade/agent/clearing. These pre-existing search/rationing rules remain on the new path. |
| `body_fast.py:36`, `:125` | At most one selected segment per route, first-row tie breaking and greedy portfolio order; a planning convention, not a physical/exact value function. |

Further inherited conventions remain active in the new body path: random-MLP toxicity/stability,
`exp(-.01/(.1+stability))` spoilage (`sim.py:1285-1288`), `.0005*exposure` health damage (`:2710`),
the `.002` excess-energy tax above 80 basal units (`:607`), and chemistry's 30% exothermic heat split
(`chem.py:1091`). Their origins predate this diff; wiring SI bodies to them does not make them physical laws.
The cited SI composition/BMR/walking data and display-only zone/color choices are not counted as uncited fits.

## Verification and limits

- 98 tests passed, 2 deselected: body/body_fast/producers/planet_gen; NUMBA_DISABLE_JIT=1; checkpoint-file tests excluded to honor the single-file write constraint.
- 23 tests passed with real JIT: body_fast and ecology_formation_perf; numba.njit was wrapped in memory with cache=False to prevent compiled-cache file writes.
- Direct probes above used the same runtime with JIT disabled; they mutate only disposable in-memory worlds.
- An in-memory BytesIO checkpoint roundtrip after 8 ticks, followed by 3 matched ticks, preserved all agent arrays, stock and main RNG state in the tested 12x12 SI world.
- `git diff --check` passed. No full 2000-tick acceptance, SDL/TUI run, GPU job or large population allocation was performed.
- Existing passing tests tolerate reservoir-relative drift and do not invalidate the absolute counterexamples above.

Fix R1/R2 before trusting physical accounting, then restore player initialization, custom-size founders and manual trading.
R8/R9 need mutation/iterator coverage; state gates need complete physical and continuation state.
The tested short checkpoint continuation worked. The no-conventions owner criterion remains unmet.
