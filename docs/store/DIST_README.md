Thermobox — Windows x64 build
=============================

Run: Thermobox.exe (double-click). The main menu opens; choose a world.

  New world        typed seed + size (small 32x32 or medium 48x48 cells, 1 km per cell)
  Reference world  seed 1, small, flags matter_effects,modifiers -- the world the
                   development numbers in docs/store/STEAM_PAGE.md were measured on
  Load             a saved world from the saves folder (see below)
  Settings         language (English/Russian), window mode, render scale, vsync,
                   volume, camera sensitivity
  Credits          asset and engine licences

This build is self-contained: the simulation server (Python) is in
runtime\ and is started by the game automatically. No Python install needed.

In the world
------------
  Middle-drag          orbit (yaw/pitch)
  Right-drag           pan across the map; W A S D or the arrow keys also pan
  Mouse wheel          zoom
  Q / E                rotate the view left / right
  Click an organism    open its card: body composition, limiting element, energy,
                       generation, last decision and the candidates it weighed
  F                    follow the selected organism; Esc releases the camera
  Space                pause / resume
  H                    legend
  L                    world chronicle
  M                    map
  Esc                  pause menu (Save, Load, Settings, Quit)
  Speed row (|| 1x 4x 16x 64x)   how fast the client asks the simulator to step;
                       one tick is one hour of world time. The simulation itself does
                       not change with speed.
  Right-hand feed      births, deaths and trades as the simulator reports them; click a
                       line to fly the camera there.

Where things live
-----------------
Saves and settings: %APPDATA%\Godot\app_userdata\Thermobox\
  settings.cfg     language / window / render scale / vsync / volume / camera sensitivity,
                   and the [hints] section (which first-run hints were shown, whether
                   hints are enabled)
  saves\*.npz      world checkpoints (+ .bridge.json sidecar with tick and metadata)

Logs: the simulation server appends its errors and tracebacks to
  %APPDATA%\Godot\app_userdata\Thermobox\logs\server.log
If the client cannot start the server, the in-game error screen offers Retry and
"Open log folder". To run the server by hand
(for diagnosis), the bundled runtime accepts the same arguments as the development one:

  runtime\python.exe -B runtime\server\scripts\godot_server.py --seed 1 --size small --mode tcp --port 8765

Known problems
--------------
- The event feed can skip stretches at high speed. The client pulls the event list once per
  rendered frame and the simulation keeps only its last 5000 events, so at 64x the feed shows
  a sample of what happened, not everything. The birth/death/trade counters in the top bar
  are always current.
- Climate is off by default. It can be enabled with the `climate` flag, but the game does
  not pass flags from the menu; it costs about 2.2x the wall time per tick (4.86 vs 10.52
  ticks/s on the reference world, measured).
- The observer is a viewer: there is no in-world player character and no build mode in this
  build.
- Two world sizes only: small and medium. `large` exists in the engine but is not offered by
  the menu.
- Windows x64 only. No other platform has been built or tested.
- Hardware tested: one Windows 11 machine (8-core CPU). If the game fails on your machine,
  the error overlay and the terminal output above are the two things to report.

3D assets: Quaternius, CC0 1.0. Engine: Godot 4.7.2 (MIT). Simulation: Thermobox Python
engine (numpy 2.5.4, numba 0.68.1, llvmlite 0.50.0, bundled in runtime\).
See the in-game Credits screen.
