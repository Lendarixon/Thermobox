# P8h-W: physically consistent planet generator (zones, not biomes)

## 1. Rule

One consistent physical system; no hard-coded conventions. Biomes are a
convention: in reality they are spectra of complex systems with different
compositions. The generator builds a PLANET (star flux, orbit-averaged
insolation, axial tilt, Bond albedo, greenhouse forcing, lapse rate,
elevation), picks a SOLVENT and a chemical BASIS OF LIFE from tabulated
properties, and derives continuous ZONE coordinates
(temperature, liquid-solvent availability, insolation, elevation).
Earth biome names are only labels for the ends and midpoints of that zone
compass (nearest reference point). Physics reads the continuous values,
never the label.

## 2. Formulas

Radiative balance by latitude (annual mean, area-normalised to keep the
global budget S(1-A)/4 exact):

    q(lat) = raw(lat) / <raw>,  raw = max(0.15, 1 - (0.62+0.10 sin tilt) sin^2 lat)
    T(lat, h) = ((S (1-A) q(lat)) / (4 sigma))^1/4 + G - lapse * h

with S = stellar flux at orbit, A = Bond albedo, G = greenhouse warming,
lapse in K/km, h = land height in km (relief_m maps elevation 1.0 to peak).
Ocean cells get no lapse cooling. Simulation temperature T_sim = T_K / 298.15.

Liquid-solvent availability per cell:

    liquid = 1 (ocean) or 0.30 + 0.55*drain + 0.15*lowland (+0.10 coast)
             ... but 0 wherever T is outside the solvent's [mp, bp] range,
    drain = clip(river*2.5, 0, 1) (terrain rivers/basins reused),
    lowland = 1 - land height fraction.

Solvent choice: the formable candidate (all elements in the real set
H C N O F Si P S Cl) liquid over the largest cell area; ties broken by
table order (deterministic).

Life basis: scored ONLY from `real_elements.json` bond enthalpies:

    score = valence + (E_self_single / RT_mean)/25 + n_bond_pairs/4,
    valence >= 3 required (H, O, F, S, Cl excluded),

RT_mean = 2.4790 * T_mean/298.15 kJ/mol. With the real table C wins
(valence 4, strongest self-bond 348 kJ/mol, 16 distinct bond pairs).
Kinetic barrier for productivity: Ea = E_self_single/8
(43.5 kJ/mol for C; residual barrier after enzymatic catalysis),
Arrhenius factor exp(-Ea/(R T)) normalised to 1 at T=1:

    kin = exp(-Ea/(RT_ref T_sim) + Ea/RT_ref),  RT_ref = 2.4790 kJ/mol.

Primary productivity potential (world_geo habitability):

    prod = insol x liquid x kin,
    habitability = prod / mean(prod over productive land), 0 on water.

Movement cost: roughness = (1+4*slope)(1+0.6*veg)(1+1.5*depth),
veg = insol*liquid*kin (vegetation obstruction), depth = normalised
submersion. Deep water impassable (inf), as before. No lookup tables:
`biome_hab_map` and `biome_cost_map` are deleted; `terrain["biome"]`
holds the display-only zone label id 0..10 (key kept for rendering/saves).

Labels: nearest Earth reference point in zone space with weights
(T x3, liquid x2, insol x1, elevation x1.5); water surfaces are labelled
by phase (nearest of ocean/ice). References (T_sim, liquid, insol, elev):
ocean (1.00,1.00,0.95,0.15), ice (0.80,0.05,0.40,0.30),
tundra (0.88,0.25,0.55,0.45), taiga (0.93,0.45,0.65,0.45),
temperate_forest (0.97,0.70,0.85,0.45), grassland (1.00,0.40,1.00,0.45),
desert (1.06,0.08,1.15,0.45), savanna (1.03,0.35,1.10,0.45),
rainforest (1.02,0.95,1.05,0.42), wetland (0.99,1.00,0.90,0.38),
alpine (0.86,0.30,0.90,0.85).

## 3. Every parameter's source

| parameter | range | source / meaning |
|---|---|---|
| stellar flux S | U(1450,1650) W/m^2 | Earth 1361 (Kopp & Lean 2011, SORCE/TIM); warm world near inner HZ |
| Bond albedo A | U(0.22,0.30) | Earth ~0.30 (CERES, Stephens+ 2015); ocean-dominated, little ice |
| greenhouse G | U(38,50) K | Earth ~33 K (Hartmann 1994); denser CO2/H2O atmosphere |
| axial tilt | U(5,30) deg | Earth 23.44 (Berger 1978) |
| lapse rate | U(4.5,6.5) K/km | Earth ~6.5, moist adiabat (ICAO standard atmosphere) |
| relief | U(5000,7500) m | Earth Everest 8848 m; Earth-like orogeny |
| sigma | 5.670374419e-8 | CODATA 2018 |
| T_REF / RT_REF | 298.15 K / 2.4790 kJ/mol | `real_elements.json` (RT at 298.15 K; sim T=1) |
| solvent mp/bp | table | `solvents.json`: H2O, NH3, HF, CH4, H2S at ~1 atm (NIST, CRC) |
| bond enthalpies | table | `real_elements.json` (Atkins/CRC averages) |

Ea derivation note: Ea = E(C-C single)/8 = 348/8 = 43.5 kJ/mol, i.e.
Ea/RT_ref = 17.5, giving a Q10 ≈ 1.8 at 298 K (textbook enzyme kinetics).

## 4. Sample planets (seeds 1-5, medium 48x48)

All five: solvent H2O, life on C (C score highest in every case).

| seed | summary | T range (K) | predicted N | n_hab |
|---|---|---|---|---|
| 1 | Planet: 285 K mean, solvent H2O, life on C | 239.5-322.7 | 189 | 1074 |
| 2 | Planet: 285 K mean, solvent H2O, life on C | 219.8-322.4 | 202 | 1149 |
| 3 | Planet: 293 K mean, solvent H2O, life on C | 249.2-327.9 | 199 | 1130 |
| 4 | Planet: 289 K mean, solvent H2O, life on C | 248.5-322.9 | 184 | 1049 |
| 5 | Planet: 289 K mean, solvent H2O, life on C | 242.3-324.2 | 183 | 1041 |

Zone shares (seed 1): ocean .34 (liquid surface) / ice .25 (frozen ocean +
cold land) / savanna .13 / grassland .08 / alpine .09 / tundra .05 /
taiga .03 / rainforest .01 / temperate_forest .01 / wetland+desert <.01.
(Seeds 2-5 differ in detail; ocean .32-.34, ice .20-.27 in all five.)

## 5. Carrying capacity: predicted vs measured

ETA_CAPTURE = 0.18 retained. N-start runs (start at predicted N):

| seed | predicted | alive@800 (raw Sim) | capture=alive/N_raw | alive@800 (play) |
|---|---|---|---|---|
| 1 | 189 | 170-197* | 0.18* | 136 |
| 2 | 202 | 171* | 0.15* | 167 |
| 3 | 199 | 162 | 0.147 | 158 |
| 4 | 184 | 150 | 0.146 | - |
| 5 | 183 | 142 | 0.140 | - |

\* seeds 1-2 raw-Sim values at t=500/1000/1500 (stable 170-197, births ~= deaths).
Play runs decline a further ~10-15% (a harvesting player + successor churn)
but stay viable: never extinct, never at max_agents (PLAY_ACCEPT OK).

How ETA could be derived: replace the fitted 0.18 by the product of the
named loss factors it absorbs (0.6 grazer conversion, 1/(1+0.025*load)
toxicity, foraging interception probability, 1/4 decision duty cycle,
movement/spoilage/reproduction overhead) -- currently measured jointly.

## 6. Speed

Raw Sim on 48x48 geography: 79-94 ticks/s. Interactive Game
(play_accept, top speed): 68-83 ticks/s. UI smoke: SDL 300 frames +
TUI 12 frames OK. Mass drift < 1e-6 in all runs.
Mass bookkeeping is unchanged (`influx_total` adjustment identical);
`GeographyLayer.state_dict/load_state_dict` round-trips the new fields.
