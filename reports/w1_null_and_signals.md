# W1: null model vs signals (seeds 1,2,3; 1000 ticks; n=300; 24x24)

Scripts: `scripts/null_model_compare.py`, `scripts/signal_report.py`.
Raw JSON: `reports/w1/` (`null_seed*.json`, `signals_seed*.json`, summaries).
Base Sim only; info_channels flag on for the signal runs. No core files changed.

## 1. Barter vs zero-intelligence null

Method: every barter trade recorded via existing `ExchangeAudit.trade`;
real resale share = `null_market.resale_share`. Null: per tick with k real
trades, `null_market.simulate` on that tick's inventories/cells truncated
to k trades, pooled across ticks; 20 draws; agent ids kept stable.

| seed | n_trades | real resale | null mean | null p5 | null p95 |
| --- | --- | --- | --- | --- | --- |
| 1 | 6 | 0.167 | 0.108 | 0.000 | 0.333 |
| 2 | 0 | 0.000 | 0.000 | 0.000 | 0.000 |
| 3 | 3 | 0.000 | 0.133 | 0.000 | 0.667 |

Existing Menger / most-traded metrics:

| seed | volume leader (cid, share) | audit resale leader | audit conc. | audit retrade vol (cum.) | audit retrade rate | stability/windows |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | cid 6, 0.33 | cid 30 | 1.00 | 0.0019 units | 0.50 | 1.0 / 1 |
| 2 | none (no trades) | none | 0.00 | 0.0 | 0.00 | 0.0 / 0 |
| 3 | cid 6, 0.49 | none | 0.00 | 0.0 | 0.00 | 0.0 / 0 |

Conclusion: the "money candidate" signal is NOT above the null. Real resale
(0-0.17) sits inside the null band on every seed, and barter itself is
near-absent (0-6 trades per 1000 ticks). The seed-1 audit concentration of
1.0 is a small-sample artefact over 0.0019 retraded units. No evidence of
Menger-style money here.

## 2. Signal report (info_channels on)

(meaning, signal) pairs actually emitted, logged by wrapping
`channels.encode/transmit/decode`; topo on a seeded 1500-emission
subsample; causal influence = listener action at tick t+1 after hearing vs
nearest matched non-hear ticks, same listeners.

| seed | emissions | success | topo | entropy (nats) | hear-action pairs | CI (TV) |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 65145 | 0.273 | 0.048 | 2.07 | 65042 | 0.005 |
| 2 | 68949 | 0.287 | 0.070 | 2.07 | 68851 | 0.005 |
| 3 | 56018 | 0.280 | 0.069 | 2.07 | 55913 | 0.005 |

Top-5 signals per seed all have per-signal TV vs baseline <= 0.031.
Layer context: assoc agreement within cells 0.48-0.58, MI 0.41-0.68 bits,
distinct patterns per meaning 0.93-0.97 (of 64 possible 2-symbol patterns,
all 64 used).

Conclusion: signals are emitted constantly (~60/tick) with stable
~0.28 decode success, but topographic similarity is ~0 (no compositional
structure) and hearing a signal shifts the listener's next action by TV
~0.005 (no detectable causal influence, including per-signal splits).
Cheap talk, not communication.

## Plain conclusion

Neither money nor messaging shows above-null structure in this regime:
barter is too sparse for any resale signal to beat chance, and the
info channel carries high-volume, low-success traffic that does not
predict or change listener behaviour. Anything beyond these numbers
(e.g. why barter is sparse, whether other parameters would change this)
is HYPOTHESIS, not shown by this report.
