# PHYSICS_PLAN: physics-first consistency (owner requirement, 2026-10-28)

Owner: minimal conventions, full consistency including the composition of the agents themselves; temperature and the rest of basic physics, with non-conventional interaction. Everything an agent "is" and suffers must follow from matter (elements, compounds), energy and temperature, not from named constants.

## Audit: what is currently conventional (verified in code)
| Item | Now | Convention |
|---|---|---|
| Elements | 10 per seed (8..16), random mass/valence/electronegativity/rarity | abstract; no radius, specific heat, ionisation |
| Compound properties | 10 outputs of a seeded random MLP of graph features (`chem._forward`); only energy_yield is derived from formation energy; power/defense partly | toxicity, hardness, density, stability, nutrition, retention are NAMES on random outputs |
| Temperature | none | -- |
| Reaction rates | barrier paid in energy; no rate law | no kinetics, no entropy term in dG |
| Agent body | energy scalar + health scalar; no matter | body is not matter; metabolism = constants |
| Toxicity | property x exposure -> health/energy loss (coded) | not a reaction with body matter |
| Metabolism | base_metab constant + gene cost | not entropy/decay of body structure |
| Ageing | Weibull hazard on a constant lifespan | not damage accumulation |
| Inheritance of knowledge | KNOWLEDGE_FRACTION = 0.3 automatic | pure convention |
| Offspring endowment | energy scalar moves parent -> child | not matter |
| Seasons/light | sun energy constant per cell | no latitude/time structure |

## Target model (v2, behind cfg.physics, default OFF until gates pass)
1. Elements with physical trends: mass, covalent radius, electronegativity, valence, specific heat, bond-energy scale generated with periodic-like trends (families/periods); N configurable 8..32.
2. Thermodynamics: dG = dH - T dS (dS from change in particle number/configurational entropy of the graph rewrite); reaction rate k = A exp(-Ea/kT) (Ea from the barrier); temperature field T[cell]; heat capacity from cell matter; conduction (diffusion), absorbed solar flux by latitude/terrain/albedo, radiative loss ~ T^4; reaction heat heats the cell; agent body exchanges heat with its cell (surface ~ mass^(2/3)).
3. Compound properties DERIVED: density = mass / volume (volume from radii), hardness ~ bond energy density, stability = reaction barrier, reactivity/toxicity = computed by trying reactions between the substance and the body's constituents (dG<0, released heat, consumed essential matter), nutrition = fuel value for body metabolism, melting-like threshold from bond energy / T. The smooth learnable function stays ONLY for agents' beliefs (L2), not for the world.
4. Agents composed of matter: body = element/compound inventory (structural matter + fuel store). Energy store = chemical energy of body fuel. Metabolism = reactions on body fuel at body temperature (Arrhenius), basal cost = structural decay rate (entropy) ~ body mass x rate(T). Health = integrity of structure (fraction of intact structural matter); essential-element deficits (Liebig at body level). Heat produced by metabolism leaves through the surface.
5. Reproduction = matter transfer (child body built from parent's matter and food), mass conserved. Heritable genome = enzyme/physiology parameters (e.g. optimal temperature, efficiency), no free-floating traits.
6. Death = body decays into compounds returned to the cell; ageing = accumulated damage from side-reactions and failed repair (repair costs energy, genome sets efficiency); lifespan emerges.
7. Knowledge transmission only through the information channel (cost, noise, trust); no automatic fraction. Offspring learn by proximity/ostension.
8. Decision utilities: keep belief-based utility, but "needs" come from body state (fuel/temperature/integrity), and expected effects from beliefs about physical properties (agents' L2 over derived properties).

## Milestones (each: pure module + tests -> layer/flag -> viability gates -> honest report)
- P1 (now): `thermobox/physics/elements.py` + `thermo.py`: element table with trends, entropy/dG(T), Arrhenius rates, temperature field step (solar, conduction, radiation, reaction heat) as pure numpy with tests (energy conservation of heat, equilibrium, monotonic Arrhenius, T-dependence of dG sign).
- P2 (now): `thermobox/physics/props.py`: derived compound properties from graph + element table (density, hardness, stability, reactivity) and `toxicity_against(body_composition, substance)` via candidate reactions; tests (monotonic, deterministic, no random network).
- P3: body composition layer (`PhysicsLayer`): per-agent body matrix, metabolism = reactions, integrity/health, heat exchange; flag `physics`.
- P4: matter-based reproduction, death decay, wear-based ageing, knowledge only via channels.
- P5: temperature-aware decisions (thermal niche gene), seasons/latitude; viability tuning on seeds 1..3; metrics (body mass distribution, temperature stress deaths, reaction heat budget, mass/energy closure).
- P6: GPU port of the physics layer (after v2 stabilises; baseline GPU cards G1-G6 are reusable infrastructure: layout, rng, binning, ecology, knowledge kernels).

## Honest scope note
This is a rewrite of the core mechanics. Tonight: P1 + P2 as tested pure modules (no sim integration) and, if time allows, P3 integration as a layer. Full v2 viability tuning is multi-day. Do not claim "fully consistent" before P3-P5 gates pass; the report lists every remaining convention.
