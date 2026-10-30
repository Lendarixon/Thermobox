# W3: fix two consistency defects left by W/W2 (Thermobox)

emode run_id: thermobox-playable-8h-20261030. Repository root: C:/Users/ninja/Desktop/Thermobox (current directory).
Python `venv\Scripts\python.exe`, env `PYTHONPATH=<root>`, `PYTHONIOENCODING=utf-8`. No git commands.
Do NOT touch sim.py, contracts.py, decide_energy.py, genetics.py, knowledge.py, chem.py, ecology.py.
Files you may edit: thermobox/planet_gen.py, thermobox/terrain.py, thermobox/world_geo.py, thermobox/worldgen.py,
thermobox/data/surface_reservoirs.json, tests/test_planet_gen.py, reports/p8h_W2_reservoirs.md (append a W3 section).
You may NOT edit tests/test_terrain.py or tests/test_world_geo.py.

## Defect 1: old contracts broken
`tests/test_terrain.py` (4 failures) and `tests/test_world_geo.py::test_determinism_same_seed`,
`::test_state_roundtrip_and_metrics` fail since W: `generate_planet` now returns a nested `planet` dict inside the
dict of arrays and/or changed the meaning/range of existing fields (e.g. temperature). Restore the documented
contract of `generate_planet` (every value an array of the documented shape/dtype/range; `temperature` in [0, 1]) and
expose the new physical quantities under NEW keys (e.g. `temperature_K`, `liquid`, zone coordinates) or a separate
function/attribute, so the old tests pass unchanged and the new physics is still used by world_geo.

## Defect 2: per-element normalisation destroys real abundances (owner's consistency rule)
W2 divides each element's reservoir by its own land mean and sets every element's land mean to 18.0. That makes P as
abundant as O — a convention that erases the physics just computed. Use ONE global scale factor for all elements
(chosen so that the planet-wide total accessible moles is of the same order as before), keeping the true relative
abundances between elements from rock + solvent + air. Same for ocean cells (no per-element calibration). Report
again: per-element land means, CV, correlations, limiting shares relative to the body profile in
`docs/BODY_DESIGN.md` (CHNOPS birth composition) — i.e. which element limits a body where.
If the default game world (`play.build_game` default) can no longer sustain a population because the current
(pre-P1) food rule picks a different homodimer, report it with numbers instead of re-normalising; a separate task
(P1) replaces food selection with producer chemistry.

## Acceptance (lead re-runs)
`python -m pytest -q tests/test_terrain.py tests/test_world_geo.py tests/test_planet_gen.py tests/test_worldgen.py
tests/test_goals.py tests/test_ui_text.py` all pass; `python -B scripts/accept.py --level hash` -> match;
`python -B scripts/energy_hash.py` unchanged; `python -B scripts/play_accept.py --seeds 1,2,3 --ticks 800 --jobs 3
--tag W3` result reported (OK or the honest failure). Finish with at most 10 lines.
