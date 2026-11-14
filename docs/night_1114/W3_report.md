# W3 Report — UI Legibility & World Liveliness

**Owner:** W3  
**Status:** Complete & Verified

## What Was Implemented
1. **Localization (`godot/scripts/ui/Loc.gd`)**:
   - Unified `en` (default) + `ru` string table.
   - Live language toggle in Settings (`[Esc]`) that updates all HUD badges, side panels, hotbar, and modals immediately.
2. **Reverse-TRPG Body HUD (`godot/scripts/Main.gd`)**:
   - Removed `HP %` from the top-right HUD.
   - Added `VIT`, `STA`, `STR`, `MET` badges displaying `x/128 # y` directly from `derived.trpg`, plus `Lim`, `φ`, and `BMR` hours remaining.
   - Added causal hover tooltips (`tooltip_text`) reading strictly from `derived.si` (energy kJ/cap, BMR kJ/day, walk cost kJ/km, dry/water/total kg, limiting element, element ratios).
3. **Body Needs Panel (`godot/scripts/ui/BodyNeedsPanel.gd`)**:
   - Displays Liebig limiting element, progress bar to `φ = 1.00` and fission (`2×`), energy reserve in hours at current BMR, and a nearest-biomass/prospect compass from `overworld_data` with quick `Harvest`, `Consume [C]`, and `Show on Map` actions.
4. **Overworld Map Mode (`godot/scripts/OverworldView.gd`, `godot/scripts/ui/OverworldMapModal.gd`)**:
   - Added 6 lenses: Biomes, Temp (K), Biomass, Agents, Prospect (Liebig), Elevation.
   - Added dynamic legend with units, player marker, selected cell reticle, and a Cell Card showing temperature, elevation, water/river, biomass, agents list (clickable to open Agent Card), and a **"Go There (Walk)"** button that steps `move` actions toward the target cell.
5. **Event Feed & World Chronicle (`godot/scripts/ui/EventFeedPanel.gd`, `godot/scripts/ui/ChronicleModal.gd`)**:
   - Right-column RimWorld-style letter feed with 3 importance levels (info, warning, critical), sourced from `milestones`, `status`, and player shortage/energy state; clicking a letter focuses the map on its cell.
   - World Chronicle (`[L]` / `[N]`) with `Day • HH:00 (t=T)` timestamps and category filters (All, Births, Deaths, Trades, Notes).
6. **Agent Card (`godot/scripts/ui/AgentCardModal.gd`)**:
   - Clicking an organism in 3D or on the map cell card queries `agent(agent_idx)` and shows age, parent, generation, position, last action, CHNOPS body composition bars (kg), limiting element, `x/128 # y` stats, and social actions (`Offer Barter`, `Imitate`, `Seize`).
7. **Death & Succession Recap (`godot/scripts/ui/DeathRecapModal.gd`)**:
   - Displays cause of death, time lived, generation/children/lineage score, meals/trades/harvests, and **"Continue as Descendant"** (`succeed_player` with graceful fallback to `action`).
8. **First 10 Minutes Contextual Hints (`godot/scripts/ui/ContextualHints.gd`)**:
   - State-driven (non-timer) cards for first open, first metabolic deficit, first trade, and first nearby death, with Dismiss and Disable Hints.
9. **Cleanup & Time Controls (`godot/scripts/Main.gd`)**:
   - Removed duplicate `chunk` RPC in `_on_player_chunk_crossed`.
   - Hotbar now populates from player's actual `inv` sorted by mass (no hardcoded Earth formulas).
   - World clock (`Day D • HH:00 (t=T)`), `"1 tick = 1 hour"` label, and `1×` / `4×` / `16×` speed controls.
   - Added `--open-ui=map|chronicle|agent|death` support in `_parse_screenshot_args`.

## Verification
- **Script Parse Check (`--check-only`)**: All 10 UI scripts (`ThemeHelper.gd`, `Loc.gd`, `OverworldView.gd`, `BodyNeedsPanel.gd`, `EventFeedPanel.gd`, `OverworldMapModal.gd`, `ChronicleModal.gd`, `AgentCardModal.gd`, `DeathRecapModal.gd`, `ContextualHints.gd`) and `Main.gd` parsed with zero `SCRIPT ERROR` / `Parse Error`.
- **Headless Smoke Test (`SmokeTest.gd`)**:
  `GODOT_SMOKE_OK tick=6 alive=101 compounds=43 chunks=25 verts3d=28454 organisms=1 vit=128/128 # 68.72 kg`
- **Visual Screenshots** (zero script errors):
  - `docs/night_1114/W3_hud.png`
  - `docs/night_1114/W3_hud2.png` (`--step-before-shot=40`)
  - `docs/night_1114/W3_map.png` (`--open-ui=map`)
  - `docs/night_1114/W3_chronicle.png` (`--step-before-shot=40 --open-ui=chronicle`)

## Notes / Remaining Polish
- Some secondary strings inside the pre-existing `[B]` Catalog and `[E]` Matter Lab modals still use the original Russian labels; all primary HUD, needs, map, event feed, chronicle, agent card, death recap, settings, and help UIs are localized (`en` / `ru`).
