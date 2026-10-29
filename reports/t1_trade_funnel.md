# T1 trade funnel (400 ticks, n=300, 24x24; seeds 1-3; legacy + energy)

Script: `scripts/trade_funnel.py` (wraps `Market` methods in-script only; no core edits).
Raw JSON: `reports/t1/` (`funnel_<decider>_seed<k>.json`).

| decider | seed | OFFER chosen | ACCEPT chosen | offers posted | ACCEPT posted | pair attempts | early-no-pair | pair no-trade | swaps tried | swap ok | completed trades |
|---|---|---|---|---|---|---|---|---|---|---|---|
| energy | 1 | 1 | 5 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| energy | 2 | 4 | 4 | 4 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| energy | 3 | 3 | 2 | 3 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| legacy | 1 | 147 | 101 | 147 | 101 | 4 | 0 | 1 | 3 | 3 | 3 |
| legacy | 2 | 172 | 140 | 172 | 140 | 0 | 0 | 0 | 0 | 0 | 0 |
| legacy | 3 | 99 | 75 | 99 | 75 | 3 | 0 | 0 | 3 | 3 | 3 |

Market-call breakdown (`clear_cell` invocations, legacy): 988/1242/692 calls per
seed, of which lone-OFFER self-pair (`market.py:221-222`, acceptors-set is the
offerer itself via `sim.py:1510-1511`) 580/688/390 and lone-ACCEPT empty-left
(`market.py:218-219`) 404/554/299. Real pair attempts: 4/0/3. Energy: 20-32
calls, all lone-trader no-ops, 0 pair attempts.

Co-location / goods (10-tick samples): 1.22-1.34 agents per occupied cell,
34-45% of agents share a cell. Legacy: mean inventory diversity 1.6-2.0
distinct goods, 70-77% of shared cells hold >=2 distinct goods. Energy:
diversity 0.49 (inventories near-empty; shared cells ~never hold 2 distinct goods).

## Bottlenecks (numbers above; file:line of the causing code)

1. Traders never meet (dominant, both deciders). 99.8% of `clear_cell` calls
   are lone-trader no-ops (`market.py:218-222`); only 7 genuine `_pair`
   attempts in 3x400 ticks despite 734 legacy OFFER+ACCEPT decisions, because
   two `_offers` members are essentially never in one cell on overlapping
   ticks (`_offers` persist ~4 ticks via `sim.py:1611-1614`, `decide_period`
   `sim.py:293`). Physical co-location is common, joint trade-intent
   co-location is not.
2. Energy decider never tries (0 trades, 0 attempts). OFFER/ACCEPT are valued
   at mu=0, tie-with-IDLE (`decide_energy.py:380-385`) -> chosen 5-8x per
   ~30k decisions (~0.02%). Legacy's 0.4-0.6% (`sim.py:847-852`) is already
   ~100x too thin to produce meetings.
3. Ruled out (NOT bottlenecks): conditional on meeting, 6/7 `_pair` attempts
   complete; `_swap` mutual-gain gate (`market.py:125-127`) rejected 0,
   remove-short/add-fail 0; quote-overlap floor (`market.py:175-189`) >=1
   rejection total; `_pair` early-no-pair (`market.py:138`) 0; legacy goods
   availability 70-77%. `ExchangeAudit.trade` (`metrics.py:373-405`) is
   passive recording, never a filter.

HYPOTHESIS (not shown by the numbers): why legacy OFFER utility sits at ~0.5%;
whether longer offer persistence, denser grids, or directed meeting would raise
meetings; what keeps energy inventories near-empty.
