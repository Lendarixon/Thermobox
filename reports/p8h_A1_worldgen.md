# P8H A1 — world generator with carrying-capacity agent count

## Formula

Per-cell plant growth cap at zero toxic load (molecules/tick):

    g = 0.32 * sunlight / exergy

World food-molecule flux `F = n_hab * g`; usable food-energy flux
`E = F * exergy * assim_eff` (exergy cancels: `E = n_hab * 0.32 * sunlight * assim_eff`).
Per-agent maintenance `C = base_metab * (0.7 + 0.6 * g_metab) + gene_cost(neutral)`.
Raw headcount `N_raw = E / C`; **predicted `N = round(0.18 * N_raw)`**,
`max_agents = 4 * N`.

## Factors and source lines

- `sunlight` (4.0 energy/cell/tick): `thermobox/ecology.py:132` (`self.sunlight = 4.0`),
  read from the probe `Sim.eco.sunlight`.
- Growth cap `0.32 * sunlight / exergy / (1 + 0.025 * load)`: `thermobox/ecology.py:385`;
  load taken as 0 (upper bound; realized load derating lives in ETA).
- `exergy` = food dimer value: `thermobox/chem.py:326` (`exergy_value`),
  food cid selected `thermobox/sim.py:337-342` (max exergy*cap-mean edible homodimer).
  Measured: seed1 175.9, seed2 199.7, seed3 381.2 (real-elements chemistry).
- `n_hab`: cells with `cap[:, food_element] > 0` after geography scales `eco.cap`
  by habitability and zeroes oceans: `thermobox/world_geo.py:101-108`.
  Medium: 1041-1163 of 2304 cells.
- `assim_eff = min(0.95, 0.8 * trait(neutral, G_ASSIM))` = 0.8016:
  consume path `thermobox/sim.py:1272`, trait map `thermobox/genetics.py:37-41`,
  neutral byte 128 (≈ range midpoint).
- `C = base_metab*(0.7+0.6*128/255) + gene_cost(neutral 128-row)` = 1.051:
  metabolism tick `thermobox/sim.py:1861-1866`, gene cost `thermobox/genetics.py:57-68`.
- `ETA_CAPTURE = 0.18`: mean measured capture efficiency over seeds 1-5
  (alive@t500 from 1500-start 48x48 geography runs ÷ raw flux headcount;
  per-seed etas 0.193/0.168/0.183/0.185/0.172).
  Absorbs grazer interception (`0.6*eaten`, `0.025*g` in `_biology`),
  load derating, foraging shortfall (15 actions, Gumbel noise, decide every 4th tick),
  movement (0.1/tick), spoilage, reproduction overhead. No physics changed.

## Measured equilibrium vs predicted (start at N, alive at t=1000, raw Sim)

| world | seed | predicted | alive@t1000 | min | ratio |
|---|---|---|---|---|---|
| medium 48x48 | 1 | 189 | 187 | 138 | 0.99 |
| medium 48x48 | 2 | 204 | 188 | 155 | 0.92 |
| medium 48x48 | 3 | 199 | 184 | 156 | 0.92 |
| small 32x32 | 1 | 82 | 77 | 64 | 0.94 |
| large 64x64 | 1 | 338 | 314 | 285 | 0.93 |

All within the required 0.5x-1.5x band; population never near `max_agents` (4x).
`play_accept.py --seeds 1,2,3 --ticks 1000` (Game path, +1 player agent): OK.

## Speed

Raw Sim: small ~179 tps, medium ~70-80 tps, large ~57 tps. play_accept Game: 68-82 tps.

## Tests

- `pytest tests/test_worldgen.py -q`: 10 passed.
- `scripts/accept.py --level fast`: 124 passed; `--level hash`: match.
- `scripts/play_accept.py --seeds 1,2,3 --ticks 1000 --jobs 3 --tag A1`: PLAY_ACCEPT OK.
