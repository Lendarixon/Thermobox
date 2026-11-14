# H16 Report — Readable Climate Events in Feed & Chronicle

## What Changed

1. **`godot/scripts/ui/Loc.gd`** (lines 187–198 `en`, lines 558–569 `ru`)
   - Added localization keys for climate events and SI energy units (`obs_feed_lightning`, `obs_feed_lightning_noenergy`, `obs_feed_fire_start`, `obs_feed_fire_start_nofuel`, `obs_feed_fire_out`, `obs_unit_J`..`obs_unit_TJ`) and the chronicle filter (`obs_chron_filter_weather`: `"Weather"` / `"Погода"`).

2. **`godot/scripts/ui/ObserverFormat.gd`** (lines 41–53, 254–270)
   - Added `energy_unit(j: float) -> String` using standard SI metric prefixes ($10^3$–$10^{12}$: J, kJ, MJ, GJ, TJ) and localized unit labels.
   - Added `lightning`, `fire_start`, and `fire_out` branches in `format_event(ev)`:
     - `lightning`: formats `(cx, cy)` and `energy_J` when present (e.g. `Lightning strike at (12, 7) — 1.0 GJ`), or falls back to coordinate-only format when `energy_J` is absent.
     - `fire_start`: formats `(cx, cy)` and `fuel_mol` when present (e.g. `Fire started at (12, 7) — fuel 48.00 mol`), or falls back to coordinate-only format when `fuel_mol` is absent.
     - `fire_out`: formats `(cx, cy)` (`Fire out at (12, 7)`).

3. **`godot/scripts/ui/ObserverEventFeed.gd`** (lines 114–116)
   - Updated `_push_event` deduplication key to include `cx,cy` (`"%d|%s|%d|%s|%s,%s"`), preventing multiple lightning/fire events in the same tick at different cells from being collapsed.
   - Kept existing `IMPORTANCE_BY_TYPE.get(typ, "info")` -> `COLORS["info"]` neutral styling (no new color by event name) and existing `focus_world.emit(x_m, z_m)` click-to-jump behavior (`godot_bridge.py` `events_since` provides `cx`, `cy`, `x_m`, `z_m` on all three event types).

4. **`godot/scripts/ui/ObserverChronicle.gd`** (lines 17, 132, 146–151)
   - Added `"weather"` to `FILTERS` and added `_matches_filter(typ)` so the `"Weather"` filter matches `lightning`, `fire_start`, and `fire_out`.
   - Uses existing `ObserverEventFeed.COLORS` fallback (`"info"`) and `focus_world.emit(x_m, z_m)` on click.

## Verification

Ran Godot `--check-only` on all four modified scripts:
```
Godot_v4.7.2-stable_win64_console.exe --headless --path C:\Users\ninja\Desktop\Thermobox\godot --check-only --script <script>
```
Results:
- `res://scripts/ui/Loc.gd`: `exit=0`
- `res://scripts/ui/ObserverFormat.gd`: `exit=0`
- `res://scripts/ui/ObserverEventFeed.gd`: `exit=0`
- `res://scripts/ui/ObserverChronicle.gd`: `exit=0`

## Remaining

- Visual/runtime check in a live Godot observer session with climate events (to be covered by lead's full run/screenshots).
