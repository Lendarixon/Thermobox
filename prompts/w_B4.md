Task B4 — three independent pure-numpy modules for Kiro workers (one emode `task` each, isolated copy; fallback: muse via oc_run). Ideas come from external projects; write the code from scratch (some sources are GPL: do not copy).

Common: numpy only, no imports from the rest of thermobox, typed functions with docstrings, deterministic given an np.random.Generator. check_argv for each: ["C:/Users/ninja/Desktop/Thermobox/venv/Scripts/python.exe", "-m", "pytest", "<test file>", "-q"], timeout 300, max_rounds 2.

B4a — write_files: thermobox/physics/heat_diffuse.py, tests/test_heat_diffuse.py
`step(T, C, k_edge, dt) -> T_new` on a 2D grid with 4-neighbour edges: flux on each edge proportional to k_edge*(T_i - T_j), applied antisymmetrically so that sum(C*T) is conserved exactly; stable for dt below a documented bound (raise ValueError above it). Tests: conservation of sum(C*T) to 1e-9 relative over 1000 steps with random C; convergence to the C-weighted mean temperature; with constant C equals ordinary explicit diffusion; a hot cell with large C cools slower than with small C.

B4b — write_files: thermobox/null_market.py, tests/test_null_market.py
Zero-intelligence barter null model: `simulate(inv: (n_agents, n_goods) float array, cell: (n_agents,) int array, n_rounds, rng) -> list of trades (giver, receiver, good_out, qty_out, good_in, qty_in)`: in each round random pairs in the same cell exchange random feasible quantities (never more than held). `resale_share(trades)`: share of trades where the good given was received in an earlier trade (the resale idea behind the Menger money metric). Tests: totals per good conserved; no negative holdings; same seed -> same trades; only same-cell pairs trade.

B4c — write_files: thermobox/signal_metrics.py, tests/test_signal_metrics.py
`topographic_similarity(meanings, messages)`: Spearman correlation between pairwise meaning distances (Hamming) and message distances (edit distance). `message_entropy(messages)`. `causal_influence(listener_actions_with, listener_actions_without)`: mean total-variation distance between action distributions with and without the message. Tests: a compositional code gives topsim > 0.9; random messages give |topsim| < 0.2 on 200 samples; entropy of a constant message is 0; identical action distributions give influence 0.
