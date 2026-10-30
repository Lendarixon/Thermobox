# Rewrite the two player documents for the current Thermobox game (Gemini, edit mode)

Do NOT run shell commands. Edit ONLY `README_PLAY.md` (English) and `docs/PLAYER_GUIDE.md` (Russian). Read only files
that exist. Be accurate: describe only what the code does; when unsure, leave it out.

Sources to read: `play.py` (flags: --seed, --size small|medium|large, --agents, --legacy, --tui, --flags,
--headless-test), `ui/game.py` (HELP_LINES, key handling, rules, autopilot, goals via ui/goals.py), `ui/window.py`
(panels, keys line at the bottom), `ui/goals.py` (the 5 goals, life summary, lineage score), `thermobox/worldgen.py`
(world generator: founders per size, capacity info), and the short top sections of these reports:
`reports/p8h_W_planet.md` (planet generator, zones), `reports/p8h_U_units.md` (units: 1 km cells, 1 tick = 1 hour,
human-scale CHNOPS organisms), `reports/p8h_P1_producers.md` (producers, food from chemistry),
`docs/BODY_DESIGN.md` sections 1-5 (body, intake, private prices, trade).

README_PLAY.md (English, <= 120 lines): how to run (Windows PowerShell, venv\Scripts\python.exe play.py), flags,
what the default world is (generated planet; star, temperature, solvent and basis of life picked from data; zone
names only label climate; elemental bodies; producers make food from CO2, water and light; agents burn food with O2;
trade happens when someone holds what another lacks), the screen panels (map, your agent with BODY bars, knowledge,
goals, event log), all keys (copy the exact key list from ui/window.py bottom line and README key table, check it),
rules/autopilot, goals and lineage score, save/load F5/F9, the old world with --legacy, honest limitations
(see below).
docs/PLAYER_GUIDE.md (Russian, <= 160 lines): the same for a Russian-speaking player, a bit more explanation of the
physics chain planet -> chemistry -> producers -> bodies -> decisions -> trade, and tips (watch the lowest BODY bar;
food is the plant compound shown in the hint; elements come from the cell's stock).
Honest limitations to state in both: the founding population is a declared initial condition far below the planet's
physical capacity; human-scale organisms practically do not reproduce within a game session (bodies must double);
some numbers are still conventions listed in docs/CONSISTENCY_AUDIT_p8h.md; speed is a few to ~10 ticks/s on medium.
Final answer: at most 6 lines.
