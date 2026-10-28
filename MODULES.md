# MODULES: API contracts (workers MUST match exactly; do not edit contracts.py or other modules' files)

Import style: `from .contracts import *` and `from . import inventory as inv`. Python 3.12, numpy, numba (optional, keep pure-numpy fallback working).
Run tests with `C:\Users\ninja\Desktop\Thermobox\venv\Scripts\python.exe -m pytest -q tests/test_<module>.py`.
Agent state `a` = dict from `contracts.alloc_agents`. Agent index `i`. Deterministic: all randomness via passed `numpy.random.Generator`.
Output ASCII-only in prints/logs (console is cp1251).

## chem.py  (class Chem implements ChemAPI from contracts.py)
- `Chem(seed:int, n_elements:int)`; generates 8..16 elements (mass 1..30, valence 1..4, electronegativity, rarity) from seed, deterministic.
- Compound graphs interned: `intern(atoms,bonds)->cid`; elements are cid 0..E-1. Canonicalization must make isomorphic graphs equal (use WL-hash + sorted canonical form; <=MAX_ATOMS atoms; validity: valence not exceeded, connected).
- `formation_energy(cid)`: FIXED formula from graph: sum over bonds of bond energy (function of the two elements' electronegativity difference, bond order, masses) minus entropy-like term per atom; elements = 0. Document formula in docstring.
- `properties(cid)->float32[PROP_DIM]`: COMPUTED from graph via smooth learnable function: features(cid) (float32[8], e.g. n_atoms, mean eneg, eneg variance, mean mass, bond density, ring count, mean valence use, polarity) -> small 2-layer network with seeded weights, params in `self.prop_params` dict; method `fit(cids, targets, lr, steps)` trains it (similar structure -> similar props, test this smoothness). Property P_THRESHOLD and P_RETENTION must exist as meaningful nonlinearity/hysteresis parameters (e.g. sigmoid switch point; retention = state-holding strength) -- plus `threshold_gate(cid, x)` returning sigmoid((x-thr)*sharp) and `retained_state(cid, prev, x)` = leaky hold using retention (a computation primitive). P_ENERGY_YIELD must be consistent with -formation_energy when combusted/consumed (agents get exergy from compounds: `exergy_value(cid)` >= 0). P_POWER/P_DEFENSE derive from hardness/density/energy.
- Reactions: `candidate_reactions(cids, rng)` proposes graph rewrites (combine two compounds forming a bond; split a bond; swap an atom/bond order) among given compounds (and their elements), each a `Reaction` with dG, barrier. `react(reactants, rxn, energy_in, catalyst)` -> ReactionResult: allowed if dG<0 and barrier covered by energy_in (catalyst cid known in rxn.catalysts reduces barrier 50%) OR energy_in >= dG (forced when dG>=0). EXACT mass conservation (atom counts) and energy accounting (released + heat + stored == energy_in + sum energy of reactants - sum energy of products). Heat > 0 always for dG<0 (second law: fraction dissipated, e.g. 30%).
- `assembly_index(cid)->int`: minimal number of joining steps to build compound from elements (approximate allowed, document) with reuse of subgraphs; `n_compounds`.
- `explore_random(cids, rng)->Reaction|None` helper for agents' A_EXPLORE.
- tests: conservation (mass atom counts & energy) over 2000 random reactions, canonicalization, smoothness, determinism.

## knowledge.py  (functions; layers L0-L3)
- Slot semantic (a["m_*"] [MEM_SLOTS]): set index = hash(subj,kind) % MEM_SETS; ways = MEM_WAYS consecutive slots (set*MEM_WAYS+way). m_val[3]: K_PROP: (prop_idx, value, 0); K_PRICE: (give_cid_value_ratio..., ), K_TRUST: (trust, 0,0); K_DANGER: (danger,0,0); K_PLACE: (elem, richness, 0); K_RECIPE: (reaction_id, dG_est, 0); K_EPISODE: raw observation; K_CLASS: compressed mean.
- `mem_write(a,i,kind,subj,val,conf,tick,src=-1,hops=0, attn=1.0)`: writes into set; evicts lowest (conf*decay) way; attn (0..1, from current needs) scales stored precision: val noise sd = (1-attn)*0.3*|scale| and conf*=attn-adjusted. Returns slot or -1.
- `mem_read(a,i,kind,subj,tick, decay=0.002)->(found:bool,val:ndarray3,conf_eff:float)`: LAZY decay: conf_eff = conf*exp(-decay*(tick-stamp)); no global decay pass.
- `compress(a,i,tick)`: when a set is full of K_EPISODE for same subj kind, merge into one K_CLASS slot (running mean, conf up). L1.
- `l2_predict(a,i,feat)->float32[PROP_DIM]`, `l2_update(a,i,feat,true_props,lr, mask)`: linear model, update proportional to surprise (error); lr scaled by caller by learn gene. Returns surprise magnitude.
- `exchange(a,i,j,tick,rng,trust_ij,lie_prob_i)->int`: i tells j up to 3 most confident slots (preferring ones j lacks or has lower conf for); j stores with conf*=trust_ij*(0.9**hops+... discount per hop), hops+1, src=id of i; with prob lie_prob_i value is distorted (K_PROP value*(1+-0.5) or K_DANGER flipped). Returns count.
- `class Repo(capacity, upkeep)`: L3 shared repository for a settlement: `publish(kind,subj,val,conf,tick,contributor)`, `query(kind,subj,tick)`, `upkeep_cost()`, `decay_unsupported(tick)` drops entries not re-published within horizon. Cost expressed as energy per tick the contributors must pay (caller deducts).
- `belief_accuracy(a, idx_array, chem, tick)->float` in [0,1]: mean over agents' K_PROP slots of 1-|belief-truth|/scale (truth from chem.properties).
- tests: lazy decay, associativity/eviction, exchange discount and lying, L2 learns linear target.

## ecology.py  (class Ecology)
- `Ecology(cfg:WorldConfig, chem, rng)`: arrays stock[C,E], cap[C,E], waste_cid/qty[C,CELL_WASTE_SLOTS], bio[C,2], terrain[C]. cap from seed noise (spatial patches; rare elements rare); stock initial = 0.7*cap.
- `step(tick)`: logistic regrowth stock += r*stock*(1-stock/cap) with Liebig's law coupling: regrowth multiplier = min over a few "limiting" element ratios (define fixed dependency: element e needs element f_e present) ; also a tiny seed influx so stock never hits exact 0; waste: diffuses to 4 neighbors (rate), and waste compounds react via chem.candidate_reactions/react with ambient energy (sunlight energy input per cell per tick, so open system); Lotka-Volterra bio[C,2] (plants consume stock of a designated element, grazers eat plants) -- yield of food compounds to harvest.
- `harvest(cell,elem,amount)->float` removes from stock (never negative); `harvest_bio(cell, kind, amount)->float`; `emit(cell,cid,qty)->float` (adds to waste; if slots full, merge into least-quantity slot of lowest relevance, mass preserved); `toxicity(cell)->float` from chem.properties P_TOXICITY weighted by waste qty; `pollution_index()->float`; `total_mass()->float` (stock + waste + bio mass in element-mass units; the invariant mass of the ecology alone changes only via harvest/emit/influx -- expose `influx_total` counter); `energy_in_total`.
- tests: nonnegative, conservation with counters, Liebig limiting, diffusion conserves, determinism.

## genetics.py
- `gene(a,i,g)->float` 0..1; `trait(genome_row, g)->float` maps gene to physical trait range: define table TRAIT_RANGES per gene (assim 0.5..1.5, percept radius 1..5 cells (int), memcap fraction of slots usable 0.4..1.0, learn 0.2..2, timepref discount 0.80..0.99, risk 0..1, trust 0..1, aggr 0..1, strength 0.5..2, fecund 0.5..2, metab 0.7..1.3, speed 1..3, toxres 0..1, carry 4..20 total qty, social 0..1, longev 0.6..1.6).
- `gene_cost(genome_rows)->float32[N]`: energy per tick, CONVEX in each gene (e.g. c*g^2.5 summed, scaled so average genome costs about 8% of base metabolism); high-benefit genes must be costlier; test that max-all genome is non-viable vs mid genome in a simple fitness model.
- `crossover(g1,g2,rng)` (per-bit uniform within gene bytes), `mutate(g,rng,p=0.004 per bit)`.
- `reproduce(a, i, j_or_none, child, rng, tick, cfg)->bool`: when parent energy > threshold: parent pays child endowment energy (conserved: energy moves from parent to child, plus fixed birth cost dissipated), child genome from crossover(+mutate), inherits ~30% of parent's knowledge slots (subset, conf*0.6, hops+1), L2 weights blended*0.5, position near parent. j None -> asexual with extra mutation.
- `lifespan_ticks(genome_row, cfg)` ~ ticks_per_day*50*longev trait (death by age with soft hazard).
- `gene_diversity(a, alive_idx)->float` mean per-gene normalized variance.
- tests as above.

## market.py  (class Market)
- Ordinal value scale: `utility(a,i,cid,qty_have, chem)`: marginal value of one more unit = base_value(cid, belief props: a's L2/known props: use knowledge.mem_read K_PROP else l2_predict) * diminishing factor 1/(1+qty_have/s) * need weight (energy_need if exergy compound; element sat). `bid(a,i,cid)`, `ask(a,i,cid)` derived from marginal utility with time preference and noise; bid<ask spread from risk gene.
- `clear_cell(a, offerers:list[int], acceptors:list[int], tick, rng, chem, know)->list[Trade]`: pairs agents in a cell (random matching), finds barter (give g1 qty q1 for g2 qty q2) with positive subjective gain to BOTH (by their own beliefs, not truth), executes via inventory (mass conserved, no money, no global price). After trade both write K_PRICE belief via knowledge.mem_write (ratio) and update K_TRUST of partner (+). Trade = namedtuple(tick,cell,a_id,b_id,a_cid,a_qty,b_cid,b_qty).
- `most_traded_share(trades_window)->(cid, share)`: Menger metric: share of trades in which a good is the one given by one side that is NOT immediately consumed (proxy: share of trade volume by good, max). `price_dispersion(trades, by cell)->float`.
- tests: mass conservation, no negative inventories, both-sides-gain, determinism.

## violence.py
- `combat_power(a,i,chem)`: from strength trait * best weapon in inventory (P_POWER, P_HARDNESS); `defense(a,i,chem)`: from P_DEFENSE of inventory + home advantage +defender bonus factor 1.3.
- `seize(a, att, vic, tick, rng, chem, know, cfg)->dict(outcome, loot:dict, att_dead, vic_dead, energy_cost)`: attacker pays energy cost always; success prob logistic of (power - defense) with noise; defender advantage; victim visibility imperfect: attacker only knows believed victim inventory (from memory K_PROP/K_PRICE?) - use `perceived_loot_value` noisy; loot = fraction of victim's items, capped by attacker carry; stores K_DANGER on victim of attacker (attacked_by) and on witnesses optional; attacker writes K_TRUST decrease; combat can injure health, kill with small probability (mass of dead agent inventory dropped to cell -> returned in dict `drop` for caller to emit); spoilage: `spoil(a, idx, dt, chem)` reduces inv qty by entropy rate proportional to P_STABILITY inverse; spoiled mass returns as `waste` dict for ecology emit (mass conserved).
- `expected_gain(a,att,vic,chem)` utility for choice.
- tests: defender advantage statistical, mass conserved with drop/waste, energy cost charged.

## metrics.py
- `class Metrics(cfg)`: `snapshot(tick, a, eco, chem, trades, events)->dict` with all METRIC_KEYS, `history` list, `to_csv(path)`, `report_md(path)`. gini of energy among alive; mass_total = sum agents' inventory mass + eco.total_mass() + dead drops accounted; drift vs initial plus influx - efflux; novelty tracking: `note_new_class(cid,tick)`, `note_adoption(cid, agent_id, tick)` -> novelty_spread_ticks (ticks from first creation to 50% of reachable agents knowing/using it).
- tests with synthetic arrays.

## sim.py (written after others) / play.py / ui (later waves)
