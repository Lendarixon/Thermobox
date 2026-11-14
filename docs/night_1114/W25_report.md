# W25 — store page, Early Access FAQ, dist README

Executor: DeepSeek (W25). No commits, no push. Every number below is real output of a command
run in this session; the command is quoted next to it. Anything not measured is labelled
**not measured**.

## 0. Deliverables

| File | What it is |
|---|---|
| `docs/store/STEAM_PAGE.md` | short description (249 chars, counted), long description, honest "not in EA yet" list, 6 feature bullets each with a file/number, tags, system requirements, evidence table |
| `docs/store/EARLY_ACCESS_FAQ.md` | standard Steam EA questions: why EA, how long, full version, current state, price, community, hardware, online, saves, look |
| `dist/Thermobox/README.md` | how to run, controls, where settings/saves/logs are, known problems |
| `docs/night_1114/w25_*.py` | the measurement scripts (see §2); kept so every number can be re-run |

`dist/Thermobox/README.txt` (the old one) was left untouched; the new README is `README.md`
next to it.

## 1. What the store text claims, and where each claim comes from

The rule applied: a claim goes into the store text only if it is (a) a line of code that can be
opened, or (b) a number measured here or in a named report. The evidence table at the bottom of
`STEAM_PAGE.md` is the full mapping; the load-bearing ones:

| Claim in the store text | Backing |
|---|---|
| planet derived from seed: star, orbit, atmosphere, solvent, life element | `thermobox/planet_gen.py:118-409` (`draw_params`, `choose_solvent`, `choose_life_basis`, `derive_atmosphere`) |
| body condition `min(1, body/birth)`, Liebig limiting element | `thermobox/body.py:42-50`, `thermobox/sim.py:791-795` |
| births by mass doubling, child composition from the same element set | `thermobox/genetics.py:173-237`, `thermobox/sim.py:2812-2834` |
| barter accepted only if positive for both sides | `thermobox/sim.py:2886-2900` |
| death cause recorded | `thermobox/sim.py:2363` (`self._event("death", i, dict(cause=cause), cause=cause)`) |
| decision trace: candidates, kJ, chosen, limiting element, energy hours | `thermobox/godot_bridge.py:634-698`, `godot/scripts/ui/ObserverDecision.gd` |
| reference preset = best of 24 seeds | `thermobox/presets.py`, `docs/night_1114/W6_report.md` §2 |
| wind CFL cap 0.28 m/s; 0 burned cells in the climate demo | `docs/night_1114/W18_report.md` §2-3 |
| trade stats 22 501 / 67.7% | `docs/night_1114/W6_report.md` §3 — **W6's measurement, not re-measured here** (labelled as such in the page) |
| small/medium only in the menu | `godot/scripts/menu/MainMenu.gd:18` (`SIZES = ["small","medium"]`); `thermobox/worldgen.py:14-18` has `large` too |

## 2. Measurements (commands and real output)

Environment: `cd /c/Users/ninja/Desktop/Thermobox && unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)`.

### 2.1 Server memory and tick rate, reference world, 300 ticks

`./venv/Scripts/python.exe docs/night_1114/w25_measure.py` (working set via
`kernel32.K32GetProcessMemoryInfo` — `psutil` is not installed in the venv):

```json
{"preset": {"seed": 1, "size": "small", "flags": ["matter_effects", "modifiers"]},
 "create_s": 0.19, "step_300_s": 39.94, "ticks_per_s": 7.51,
 "rss_after_create_mb": 101.3, "rss_after_300_mb": 181.4, "rss_peak_sampled_mb": 180.6,
 "status": {"alive": 233, "births": 165, "deaths": 33, "max_generation": 4,
            "mean_energy": 114.71,
            "ledger": {"mass_drift": -8.577913828639599e-16,
                       "max_elem_rel_err": 2.913729532925799e-11,
                       "energy_balance_err": 0.00276947021484375}}}
```

An earlier run of the same script gave `ticks_per_s: 8.08` (37.13 s for 300 ticks); the spread
7.51–8.08 is machine load, not a code difference.

### 2.2 Climate cost

`./venv/Scripts/python.exe docs/night_1114/w25_climate_cost.py` (100 ticks each, same seed):

```json
{"matter_effects+modifiers":            {"s_100": 9.51,  "ticks_per_s": 10.52, "alive": 113},
 "matter_effects+modifiers+climate":    {"s_100": 20.59, "ticks_per_s": 4.86,  "alive": 115}}
```

→ climate costs 20.59/9.51 = 2.16× the wall time per tick (4.86 vs 10.52 ticks/s). The first
draft of the store page said "1.9× the tick time", which is wrong (that is a different ratio);
all three files now say "about 2.2× the wall time per tick". See §7.

### 2.3 Medium world

`./venv/Scripts/python.exe docs/night_1114/w25_medium.py`:
`medium create_s 0.25 ticks_per_s_100 5.03 alive 335` (seed 1, same flags).

### 2.4 Planet facts of the reference world

`./venv/Scripts/python.exe docs/night_1114/w25_planet.py` (via `worldgen.planet_info_from_cfg`)
and `w25_ow.py` (live `overworld` RPC):

```
summary: "Planet: 285 K mean, solvent H2O, life on C"
mean_T_K 284.9, Ea 43.5 kJ/mol, T_range [238.7, 322.6] K
star T_eff 6072.7 K, mass 2.213e30 kg, luminosity 5.566e26 W, orbit 1.739e11 m
atmosphere: pressure 101552 Pa, tau_IR 1.227, species N2 78818 / O2 20310 / CO2 847 / H2O 1577 Pa
zone shares: ocean 0.3145, ice 0.2969, savanna 0.1279, alpine 0.085, grassland 0.0723, tundra 0.0527, ...
```

### 2.5 Decision trace, live

`./venv/Scripts/python.exe docs/night_1114/w25_agent.py` — `agent` RPC, `agent_idx=0`, tick 19:

```
label "Piamam", decision.tick 19, chosen {act: consume, expected_kJ: 23381.4, expected_engine: 7.080}
candidates: consume 23381.4 | move 10967.8 | move 9903.6 | harvest 6113.7 | ...
```

### 2.6 RPC surface

`./venv/Scripts/python.exe docs/night_1114/w25_rpc.py` — 21 commands found in
`godot_bridge.rpc`; 11 answered `ok` with minimal arguments, 10 raised `KeyError` for the
arguments they need (`agent_idx`, `cx`, `path`, `action`, ...). The FAQ's "21 commands" claim
is this count.

### 2.7 Build size and the release build's own probe

- `du -sh dist/Thermobox` → `335M`; `dist/build_info.json`: exe 113 644 736 B, runtime
  227 451 013 B, total 341 096 368 B, zip 121 145 769 B.
- `du -sh dist/Thermobox/runtime/Lib/site-packages/{numpy,numba,llvmlite}` →
  34M / 30M / 116M.
- `cd dist/Thermobox && ./Thermobox.exe -- --probe-paths` →
  `DIST_PROBE release=true`, `python=.../runtime/python.exe exists=true`,
  `server=.../runtime/server/scripts/godot_server.py exists=true`.
- `dist/Thermobox/runtime/python.exe -B runtime/server/scripts/godot_server.py --help` runs
  and lists `--seed --size --agents --flags --load --preset --no-player --mode --host --port`.

### 2.8 Observer smoke (unchanged code, run to confirm the build's client still works)

`Godot ... --headless --path godot --script res://scripts/observer/ObserverSmoke.gd` →
`OBSERVER_SMOKE_OK agents=96 lod_nodes=223 max_frame_ms=6.38 on_water=1 bad_y=0`.

## 3. Short description length

`docs/night_1114/w25_count.py` extracts the block-quoted short description and prints
`len()` of the joined text: **249** characters (limit 300). The page states 249.

## 4. Things the store text deliberately does NOT claim

- No player character in the 3D client. The RPC `player`/`action`/`autopilot` exist and a
  player agent is created (`--no-player` disables it), but the observer scene has no controls
  for it; the only autopilot UI is in the legacy `Main.gd` scene, not in the menu/observer flow.
- No money, technology, language, building, violence: none of these has been observed in a
  measured world (W6 §6: `violent_deaths = 0` in all 24 seeds).
- No GPU simulation of bodies.
- No claim about GPU memory or a minimum GPU model — **not measured**; the page says so.
- No claim that climate is on by default (it is not: `WorldConfig.climate = False`,
  `thermobox/contracts.py:69`; the reference preset does not include it).

## 5. Known problems written into `dist/Thermobox/README.md`

- **No log file is written.** `Observer.gd:105-112` creates `user://godot_server.log` and hands
  the *path* to the failure overlay, but `BridgeClient._spawn_server` starts the server with
  `OS.create_process(python_exe, args, false)` (`BridgeClient.gd:80`) — no redirection, no
  capture. Measured: `%APPDATA%\Godot\app_userdata\Thermobox 3D Voxel Sandbox\godot_server.log`
  exists and is 0 bytes after runs. The README therefore says the server's output goes to the
  console the game was started from, and gives the command to run the server by hand.
- **The event feed is a tail, not a log.** Measured (`w25_deaths.py`, 300 ticks): the client's
  chronicle held 384 entries (285 trades, 87 births, 8 deaths) against the simulation's own
  counters of 165 births and 33 deaths, while `sim.events` (a 5000-entry deque,
  `thermobox/sim.py:1246-1247`) had already rolled over to ticks 217–300. Cause: the client
  polls `events_since` once per rendered frame (`Observer.gd:490-511` → `_request_events_since`)
  while the server produces events faster than that at 64×.
- **Climate off by default**, with the measured cost (§2.2).
- **Two sizes only**; **Windows x64 only**; **tested on one machine**.

## 6. First-run hints: verified visually, with a caveat

`docs/night_1114/W24_hud_close.png` (W24's screenshot, viewed with vision) shows the hint card
"*A death is a physics event*" with `Got it` / `Don't show hints` in the bottom-left of the
observer, plus the top bar, the World events feed and an agent label. So the hint card renders
in the client.

My own attempt to reproduce it headless failed and is reported as such: a throwaway script
(created, run, deleted — no repo file left) instantiated `Observer.tscn`, waited 25 s, and got
`WELCOME_VISIBLE=false`, `HINT_STATE=""`, `shown=6` — the hint queue was already exhausted from
earlier runs because `user://settings.cfg` persists `[hints] shown`, and headless has no
rendered viewport to save a PNG from. That is consistent with the W24 screenshot, not a
contradiction, but it is not an independent reproduction.

## 7. Corrections applied while writing

- Short description: I first wrote "286 chars" from an estimate; `w25_count.py` says 249 → fixed.
- Climate cost: "1.9× the tick time" was wrong for 10.52 → 4.86; the page now says "about 2.2×
  the wall time per tick (4.86 vs 10.52 ticks/s)".
- Event feed: my first draft said the feed "stops at tick ~205"; the measurement shows the
  *buffer* rolls over at ~205 and the *feed* lags behind, which is what the page now says.
- Medium world speed added after measuring it (5.03 ticks/s), instead of "slower".

## 8. Not done / left for the lead

- `dist/Thermobox/README.txt` still exists (the old short one) and now sits next to
  `README.md`. Deleting or merging it is a packaging decision — `scripts/build_release.py` is
  not mine to edit.
- `docs/store/` has no store images. `dist/verify/*.png` (menu, world, world_preset) exist and
  are usable, but a store page needs 1920×1080 capsules; **not produced**.
- Price, release date and the EA duration are left as commitments the owner must make; the FAQ
  states the policy (price rises at 1.0, EA is the lowest price) without inventing numbers.
