# Thermobox — Early Access FAQ (draft, W25)

Answers are written to be true of the build in `dist/Thermobox/` (`dist/build_info.json`:
Godot 4.7.2, Python 3.12.10, built 2026-11-14T05:55). Where a number is quoted it is measured;
the measurement is named. Where something is not measured it says so.

---

## Why Early Access?

Because the engine is the product and it is already running, while the game around it is not.

What is finished and tested: the simulation. A world is generated from a seed (star, orbit,
gravity, atmosphere, terrain), organisms are bodies of real elements with a limiting element,
they eat, barter and reproduce, and the engine keeps a mass/energy ledger that is checked as
a test. The reference world at tick 300 has 233 living organisms, 165 births, 33 deaths and a
deepest generation of 4, with mass drift −8.6e-16 **[M]**.

What is not finished: the interface between a person and that simulation. The 3D client is an
observer — you watch, inspect and follow organisms; you do not yet play as one. Climate exists
but is off by default because it costs about 2.2× the wall time per tick. Those are the two things
Early Access is for.

## Roughly how long will it be in Early Access?

Not committed yet. We will not put a date on the store page before the two blockers above are
closed and measured. The honest answer today is "at least until the client lets you act, not
just watch, and until climate runs at the default tick rate".

## How is the full version planned to differ from the Early Access version?

Planned, in order of what blocks it:

1. **Playing as an organism in the 3D client.** The simulation already has a player agent
   (`--no-player` turns it off); the client does not expose its actions yet.
2. **Climate on by default.** It works — lightning, precipitation, wind, fire — but at 4.86
   ticks/s against 10.52 without it on the reference world **[M]**. It becomes the default
   when the cost is paid down, not before.
3. **The third world size.** `large` (64×64 cells) exists in the config; the menu offers
   small and medium only.
4. **A complete event feed at high speed.** The client pulls the event list once per frame
   and the simulation keeps only its last 5000 events, so at 64× the feed skips stretches
   (measured: 384 feed entries against 165 births and 33 deaths the simulation counted in a
   300-tick run).

None of these is a promise of a feature list; they are the gaps that exist in the code today.

## What is the current state of the Early Access version?

Playable as an observer, not as a character.

- Works: world generation from a seed; reference world preset; pause/1×/4×/16×/64×; agent
  cards with the last decision and its candidate list; follow camera; event feed; chronicle;
  map overlay; save/load; English and Russian UI; settings (window, render scale, vsync,
  volume, camera sensitivity); first-run hints that can be switched off permanently.
- Off by default: climate (flag `climate`).
- Not present: player controls in the client, currency, technology, language, building,
  violence (the code path exists; no measured world produced a violent death).
- Verified on: one Windows 11 machine with an 8-core CPU. The release build's own checks
  pass (`--probe-paths` finds the bundled Python and server; menu and world screenshots are
  produced). No other hardware has been tested.

## Will the price change during Early Access?

Yes. The price will rise when the full version ships. Anyone who buys during Early Access
keeps the game at the price they paid.

## Will Early Access be cheaper?

It is the lowest price the game will ever be sold at. There is no pre-order, no founders'
pack and no paid DLC planned during Early Access.

## How will you involve the community?

Two concrete channels, both about the simulation rather than about opinions:

1. **Seeds.** Every world is a seed. Players can post a seed and the measured outcome
   (population, generations, trades, deaths by cause) and we will run the same seed on the
   development build and publish the comparison. If the numbers differ, that is a bug report
   with a reproducer attached.
2. **The ledger and the decision trace.** Both are exposed in the client and over the local
   RPC bridge (`status`, `agent`, `events_since`, `climate_overlay` — 21 commands in total,
   `thermobox/godot_bridge.py`). A player who thinks a death was wrong can open the
   organism's last decision, the candidates it weighed and the cause recorded for the death.

We will not run a roadmap vote: the design rule is that behaviour follows from one physical
and chemical system, and a vote cannot change chemistry.

## Can I run it on my machine?

See the system requirements on the store page. Measured today: the install is 335 MB on disk
(121 MB zipped), the simulation server uses 101–181 MB of RAM on the reference world, and the
world runs at 7.5–8.1 ticks/s on the development CPU. The 3D client's GPU memory use has not
been measured on any card.

## Does it need an internet connection?

No. The simulation runs locally in a bundled Python process that the game starts itself; there
is no account and no server.

## Is there a save system?

Yes. Save and load from the pause menu; checkpoints are `.npz` files plus a small JSON
sidecar, stored under `%APPDATA%\Godot\app_userdata\Thermobox 3D Voxel Sandbox\saves\`.

## Why does the game look like this?

The client renders the simulation's own numbers: terrain height, water, temperature, moisture,
and bodies built from their element composition. Nothing is placed by hand for looks. That is
also why the visual quality is uneven between worlds — a dry world and a wet world are drawn
by the same code from different data.
