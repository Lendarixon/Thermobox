# Land productivity work log

Status: implementation complete (prior worker); experiment runner added;
forced smoke passes; full 3-seed runs pending below.

Scope: optional SoilLayer, tests and CPU experiment runner only. Default Sim
and WorldConfig unchanged. No named farm, crop recipe or yield bonus.

Design (as built in thermobox/world_soil.py):
- The dissolved nutrient reservoir IS ecology.stock itself, read as element
  masses by SoilLayer.reservoir. Counted once by the existing ledger;
  layer.mass_total() is 0 (no separately owned matter).
- Cell compounds (waste store + durable MatterLayer deposits) weather into
  their actual constituent atoms by one shared law:
  Ecology.weathering_retention(cid, temperature) (minimal additive ecology
  hook: harvest_bio observation queue + shared retention + soil temperature
  field; no capacity change, no new growth equation).
- Stability slows weathering; optional physics temperature modulates it by
  Arrhenius around reference T=1. Existing _regrow/_biology consume the
  resulting stock, so yield responds through the Liebig law, not a parallel
  formula. Over-cap deposits are retained.
- Agent application is an ordinary local affordance: personal L2 predictions
  + noisy K_PLACE memory only (never truth), costs the item plus time energy
  (1 base_metab), moves inventory to the current cell only (no teleport).
  Benefit belief is a K_CLASS slot learned surprise-driven from experienced
  harvest deltas vs remembered baseline; unrewarded pending credit expires.
- Chemistry link is emergent: compounds rich in limiting elements mineralise
  into more of what _regrow needs; agent-made reaction products work the
  same way. No recipe table.

Smoke results (quick: 150 ticks, 100 agents, seed 1, 32x32):
- FORCED: treated +863.9 harvest over control 7912.6 (+10.9%), drift 2e-8.
- EMERGENCE: 0 applications in 150 ticks (exploration .025 + gain gate);
  full 1500-tick runs will show whether preference learning kicks in.

Full results (3 seeds x 1500 ticks x 1000 agents, 32x32, CPU):

FORCED (scripted inedible-matter application vs control, soil on both):
- seed 1: control 392489.9, treated 391701.8, extra -788.1 (-0.2%)
- seed 2: control 316934.2, treated 318751.8, extra +1817.5 (+0.6%)
- seed 3: control 378944.0, treated 377332.7, extra -1611.3 (-0.4%)
- applied mass 87721-207366; alive 739-834 both arms; drift <= 4.2e-7.
- Honest reading: effect is ~zero. Passive spoilage/emission already routes
  matter to the cell waste store where the SAME weathering law mineralises
  it, so active application adds no marginal nutrient. First protocol (dump
  everything incl. food) gave -38%..-63%: dumping meals starves agents;
  fixed to inedibles only.
EMERGENCE (normal agents, soil ON vs OFF):
- ON: harvest 392490/316934/378944; alive 814/808/785; applier share
  .003/.006/.003 (10/18/7 appliers); learning updates 7/16/7; applied mass
  17.3/134.9/24.6; corr(applied, harvest) +.06/+.01/+.05.
- OFF: harvest 385608/319095/370296; alive 786/781/736.
- ON vs OFF differences are RNG-stream noise; behaviour appears (rare
  exploration hits) but does not persist: preferences cannot grow because
  the experienced yield delta is ~nil (see FORCED), so support decays.
  Decision-horizon/exploration is a secondary gate, not the root cause.
Gates: drift << 1e-3 all runs; alive >= 300 seeds 1..3 with layer on PASS;
layer default off (flag only via enable_soil); Sim public API unchanged.
