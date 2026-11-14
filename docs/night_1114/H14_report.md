# H14 Report — Localization (`godot/scripts/ui/Loc.gd`)

## Summary
- Audited all `Loc.t(...)` calls (159 unique literal keys + 14 dynamic `Loc.t` call sites) across `godot/scripts/observer/**`, `godot/scripts/ui/**`, and `godot/scripts/menu/**`.
- Found 3 missing dynamic keys in **both** `en` and `ru` dictionaries caused by `ObserverMapModal.gd:393` (`Loc.t("obs_map_leg_%s" % _lens)` where `_lens` is `"temperature"`, `"biomass"`, `"density"`, `"elevation"`, whereas `Loc.gd` only had `obs_map_leg_temp`, `obs_map_leg_bio`, `obs_map_leg_elev`).
- Added the 3 missing keys to both `en` and `ru` in `godot/scripts/ui/Loc.gd`. All 314 keys in `en` and `ru` now match 1-to-1 with identical format specifiers.

## Changes (`file:lines`)
- `godot/scripts/ui/Loc.gd:228-235` (`en`): added `"obs_map_leg_temperature"`, `"obs_map_leg_biomass"`, `"obs_map_leg_elevation"`.
- `godot/scripts/ui/Loc.gd:588-595` (`ru`): added `"obs_map_leg_temperature"`, `"obs_map_leg_biomass"`, `"obs_map_leg_elevation"`.

## Verification
1. Godot syntax & script check:
   ```
   C:\Users\ninja\Desktop\Godot_v4.7.2-stable_win64.exe\Godot_v4.7.2-stable_win64_console.exe --headless --path C:\Users\ninja\Desktop\Thermobox\godot --check-only --script res://scripts/ui/Loc.gd
   ```
   Output:
   ```
   Godot Engine v4.7.2.stable.official.ed1daf0bf - https://godotengine.org
   ```
   Exit code: `0`.
2. Key parity & placeholder check across `observer/**`, `ui/**`, `menu/**`:
   - `en_keys: 314`, `ru_keys: 314`
   - Missing in `en`: `[]`
   - Missing in `ru`: `[]`
   - Format specifier (`%s`, `%d`, `%.Nf`) mismatches between `en` and `ru`: `0`

## Hard-coded English strings bypassing `Loc` (not edited)
Visible to the player in `godot/scripts/observer/**`, `godot/scripts/ui/**`, and `godot/scripts/menu/**`:

- **TRPG causal tooltips & units (`ObserverFormat.gd`)**:
  - `godot/scripts/ui/ObserverFormat.gd:121` — `"%s = φ × health; φ = Liebig minimum of body/birth element ratios.\nφ = %.3f"`
  - `godot/scripts/ui/ObserverFormat.gd:123` — `" (limiting element %s)"`
  - `godot/scripts/ui/ObserverFormat.gd:125` — `"\nBody mass: %s dry + %s water"`
  - `godot/scripts/ui/ObserverFormat.gd:134` — `"%s = stored energy / energy cap.\nStored: %s"`
  - `godot/scripts/ui/ObserverFormat.gd:138` — `"\nBasal rate (BMR): %s"`
  - `godot/scripts/ui/ObserverFormat.gd:140` — `"\nReserve at BMR: %.1f h"`
  - `godot/scripts/ui/ObserverFormat.gd:143` — `"\nWalk cost: %s per km"`
  - `godot/scripts/ui/ObserverFormat.gd:146` — `"\nGenome axis (0..255 byte read as 0..128 scale); raw trait value %s%s."`
  - `godot/scripts/ui/ObserverFormat.gd:44` — `"D%d %02d:00"`
  - `godot/scripts/ui/ObserverFormat.gd:213,216` — `"%.2f kg"`, `"%.0f g"`, `"%s u"`
- **Units & labels in cards/modals**:
  - `godot/scripts/ui/ObserverDecision.gd:125` — `"%s kJ"`
  - `godot/scripts/ui/ObserverAgentCard.gd:193-195,197` — `"kg"`, `"kJ"` passed to `ObserverFormat.num_unit`
  - `godot/scripts/ui/ObserverMapModal.gd:324,352` — `"kg"`
  - `godot/scripts/ui/ObserverMapModal.gd:368` — `"#%d (G%d) %s φ=%.2f"`
  - `godot/scripts/ui/OverworldMapModal.gd:292` — `"%s#%d (G%d) %s φ=%.2f"`
  - `godot/scripts/observer/ObserverHUD.gd:459` — `"%s · G%d · %s · %s"`
- **Chronicle / Death / Feed fallbacks**:
  - `godot/scripts/ui/ChronicleModal.gd:109` — `"Gen %d"`
  - `godot/scripts/ui/ChronicleModal.gd:112` — `"starve"` (fallback cause)
  - `godot/scripts/ui/ChronicleModal.gd:119` — raw `typ` (`"birth"`, `"death"`, `"body_trade"`)
  - `godot/scripts/ui/DeathRecapModal.gd:68` — `"starvation / metabolic failure"` (fallback cause)
  - `godot/scripts/ui/EventFeedPanel.gd:110` — `"starve"` (fallback cause)
- **Menu & config descriptions**:
  - `godot/scripts/menu/MainMenu.gd:225` — `"[color=#7f9ab3]https://quaternius.com/ — CC0 1.0 Universal[/color]"`
  - `godot/scripts/menu/MainMenu.gd:236` — `"[color=#6b8199]Python runtime bundled with the Windows build (runtime/).[/color]"`
  - `godot/scripts/menu/GameConfig.gd:131,133,134` — `"save: "`, `"preset «%s» (seed %d, %s)"`, `"seed %d, %s"`
  - `godot/scripts/menu/MenuUI.gd:103,105` — `"%.1f MB"`, `"%.0f KB"`

## Remaining
- Moving the hard-coded English strings above (especially `ObserverFormat.trpg_tooltip` and `MainMenu`/`DeathRecapModal`/`ChronicleModal`) into `Loc.gd` / `MenuStrings.gd` was out of scope for H14 (only `Loc.gd` was editable).
