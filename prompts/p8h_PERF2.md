# PERF2: make the default game world >= 12 ticks/s without changing results (Thermobox)

emode run_id: thermobox-playable-8h-20261030. Repository root C:/Users/ninja/Desktop/Thermobox (current directory).
Python `venv\Scripts\python.exe`, env `PYTHONPATH=<root>`, `PYTHONIOENCODING=utf-8`. No git commands. Nobody else
edits the repository while you work; do NOT edit ui/ or docs/.

## Goal
`play.py` default world (consistent physics: formation thermodynamics, CHNOPS bodies, producers, geography; 48x48,
300 founders) runs at ~5.5-7.5 ticks/s; target >= 12 ticks/s (play_accept measures through ui.game.Game).
Profile (lead, seed 1, ticks 100-120, cProfile, 5.3 s per 20 ticks): decide_energy.choose_body 2.0 s
(BodySnapshot.__init__ 1.1 s for 1942 snapshots — Python loops over memory slots/places/routes; value() 0.78 s for
96k calls), ecology _step_formation 1.55 s (_react_waste_formation 0.78 s: sequential candidate_reactions/intern),
sim._observe_batch/_observe_body 0.69 s, _consume_body 0.47 s, knowledge.mem_write 0.43 s (33k calls),
_clear_market_energy 0.26 s.

## Hard rules
1. Bit-identical behaviour. Gate before/after (must print exactly):
   `python -B scripts/world_hash.py --seeds 1,2 --ticks 60` ->
   seed1 38f65c5700cee7d2, seed2 d76c74712654af7e;
   `python -B scripts/energy_hash.py` -> 434939632baa13b3 / 20730d4f33874240 / dc20c557f783bbc0;
   `python -B scripts/energy_hash.py --ticks 100 --thermo formation --cfg chem_elements=real,chem_canonical=fast,n_elements=9`
   -> 281851e38babde78 / 1872164f5df9e237 / 35c5c17ba6d6605e; `python -B scripts/accept.py --level hash` -> match.
   Preserve RNG draw order, iteration order, float accumulation order. If an optimisation changes a hash, revert it.
2. No physics or rule changes, no new parameters, do not weaken tests.
3. Tests: tests/test_body.py tests/test_body_fast.py tests/test_producers.py tests/test_world_integration.py
   tests/test_worldgen.py tests/test_ecology_formation_perf.py tests/test_decide_energy.py tests/test_trade_energy.py pass.
Ideas: cache per-agent snapshot parts that do not change between decisions; vectorise memory-slot scans with numpy
masks; avoid dict/list rebuilding; numba for pure loops; reuse the BodySnapshot of a partner within a tick.
Report in NEW reports/p8h_PERF2.md: before/after ticks/s
(`python -B scripts/play_accept.py --seeds 1,2 --ticks 300 --jobs 2 --tag PERF2 --no-ui`), profiles, hashes.
Finish with at most 10 lines.
