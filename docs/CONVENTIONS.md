# Register of numeric conventions (task B1, docs/PLAN_WORKERS.md)

Classes: D = derivable from energy/mass/chemistry already in the model; P = world parameter / data; C = convention to replace.
Rows are written by workers and spot-checked by the lead; unchecked until the lead's note says otherwise.

Lead check (2026-10-29): 16 rows spot-checked against the source (sim.py 726/738/758/831/841/844/1258/1740/1742/1784/605, ecology.py 372/385, world_phys.py 482/552, world_pool.py 66): all match. Totals over parts 1-3: C 389, D 30, P 56. Written by Gemini 3.8 flash medium (3 calls, ~600k input tokens); classes are the worker's judgement, not re-derived by the lead.

## Part 1: Agent Decider (thermobox/sim.py _choose)

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/sim.py:722 | 255 | `genes = a["genome"][idx].astype(np.float32) / 255` | genome byte normalization to [0, 1] | P | uint8 genome representation depth |
| thermobox/sim.py:726 | 80 | `80 * self.cfg.base_metab` | energy threshold below which hunger rises | C | arbitrary multiple of base metabolism |
| thermobox/sim.py:726 | 40 | `40 * self.cfg.base_metab` | hunger scale / rate of increase per energy deficit | C | arbitrary hunger slope scaling |
| thermobox/sim.py:726 | 2 | `np.clip(..., 0, 2)` | maximum hunger multiplier cap | C | arbitrary upper ceiling on hunger |
| thermobox/sim.py:738 | 0.002 | `np.exp(-0.002 * np.maximum(0, self.tick - a["m_stamp"][idx]))` | memory confidence decay rate per tick | C | arbitrary memory decay half-life |
| thermobox/sim.py:751 | 8 | `np.minimum(qty, 8)` | max batch consumption evaluated for food | C | arbitrary meal intake limit |
| thermobox/sim.py:758 | 35 | `energy[row] > 35 * self.cfg.base_metab` | energy threshold to protect recipe reserves | C | arbitrary reserve protection buffer |
| thermobox/sim.py:761 | 8. | `min(8., qty[row,slot]-reserve[cid])` | max batch consumption with ingredient reserve | C | arbitrary meal intake limit |
| thermobox/sim.py:769 | 0.1 | `np.maximum(.1, ...)` | floor on believed plant energy yield | C | arbitrary minimum yield prior |
| thermobox/sim.py:785 | 1 | `1 + 4 * genes[:, G_PERCEPT]` | base perception radius | C | arbitrary trait scaling intercept |
| thermobox/sim.py:785 | 4 | `1 + 4 * genes[:, G_PERCEPT]` | perception radius range | C | arbitrary trait scaling slope |
| thermobox/sim.py:786 | 0.8 | `0.8 + 0.19 * genes[:, G_TIMEPREF]` | base time-discount factor | C | arbitrary intertemporal preference intercept |
| thermobox/sim.py:786 | 0.19 | `0.8 + 0.19 * genes[:, G_TIMEPREF]` | time-discount genetic range scale | C | arbitrary intertemporal preference slope |
| thermobox/sim.py:792 | 4 | `4 + 16 * genes[:, G_CARRY]` | base inventory carry capacity | C | arbitrary carry capacity intercept |
| thermobox/sim.py:792 | 16 | `4 + 16 * genes[:, G_CARRY]` | inventory carry capacity range | C | arbitrary carry capacity slope |
| thermobox/sim.py:793 | -30.0 | `u = np.full((n, N_ACTIONS), -30.0)` | unfeasible action baseline utility | C | arbitrary default utility floor |
| thermobox/sim.py:794 | 0.1 | `u[:, A_REST] = 0.1 + (1 - a["health"][idx])` | baseline resting utility | C | arbitrary resting preference |
| thermobox/sim.py:795 | 0.05 | `u[:, A_STORE] = 0.05 + ...` | baseline storage utility | C | arbitrary storage preference |
| thermobox/sim.py:795 | 0.3 | `... + 0.3 * (1 - genes[:, G_TIMEPREF])` | patience scaling on storage utility | C | arbitrary storage preference slope |
| thermobox/sim.py:796 | 0.01 | `food > 0.01` | minimum food threshold to evaluate eating | C | arbitrary presence threshold |
| thermobox/sim.py:796 | 2 | `2 * hunger` | hunger multiplier on consumption utility | C | arbitrary utility weight |
| thermobox/sim.py:796 | 24 | `np.minimum(food, 24)` | food saturation ceiling in consumption utility | C | arbitrary utility cap |
| thermobox/sim.py:796 | -0.5 | `... - 0.5` | consumption action effort cost offset | C | arbitrary utility penalty |
| thermobox/sim.py:796 | -30 | `np.where(food > 0.01, ..., -30)` | unfeasible consumption utility | C | arbitrary penalty |
| thermobox/sim.py:798 | 0.1 | `room > 0.1` | minimum free space to harvest | C | arbitrary inventory space threshold |
| thermobox/sim.py:798 | 0.15 | `0.15 + 2 * hunger` | base harvest motivation | C | arbitrary harvest intercept |
| thermobox/sim.py:798 | 2 | `0.15 + 2 * hunger` | hunger scaling multiplier on harvest | C | arbitrary harvest utility weight |
| thermobox/sim.py:798 | 8 | `np.minimum(..., 8)` | max batch harvest quantity | C | arbitrary harvest batch limit |
| thermobox/sim.py:798 | -1 | `... - 1` | harvest action fixed effort cost penalty | C | arbitrary utility offset |
| thermobox/sim.py:799 | -20 | `np.where(room > 0.1, ..., -20)` | unfeasible harvest utility penalty | C | arbitrary penalty |
| thermobox/sim.py:801 | 75 | `energy > 75 * self.cfg.base_metab` | energy threshold for experimental harvest | C | arbitrary energy surplus requirement |
| thermobox/sim.py:802 | 3 | `room > 3` | free space required for experimental harvest | C | arbitrary inventory buffer |
| thermobox/sim.py:802 | -20 | `np.where(..., 1 + learn_genes, -20)` | unfeasible experimental harvest penalty | C | arbitrary penalty |
| thermobox/sim.py:807 | 65 | `energy > 65 * self.cfg.base_metab` | energy threshold for scavenging waste | C | arbitrary energy surplus requirement |
| thermobox/sim.py:807 | 0.5 | `room > .5` | free space threshold for scavenging waste | C | arbitrary space threshold |
| thermobox/sim.py:809 | 0.1 | `sensed_qty[positions] >= .1` | minimum waste quantity worth scavenging | C | arbitrary perception cutoff |
| thermobox/sim.py:815 | 2. | `np.minimum(amounts, 2.)` | max waste pickup evaluated per action | C | arbitrary scavenge batch limit |
| thermobox/sim.py:817 | 2. | `scores /= 1. + held / 2.` | held waste inventory saturation scale | C | arbitrary diminishing returns parameter |
| thermobox/sim.py:818 | 0.1 | `amounts < .1` | minimum waste cutoff threshold | C | arbitrary cutoff |
| thermobox/sim.py:829 | 3 | `(1 + 3 * hunger)` | hunger scaling multiplier on move utility | C | arbitrary movement urgency weight |
| thermobox/sim.py:829 | 2 | `discount**2` | two-step lookahead discount factor | D | 2-step decision horizon (move step 1, act step 2) |
| thermobox/sim.py:829 | -0.3 | `... - 0.3` | movement effort / friction cost | C | arbitrary movement penalty |
| thermobox/sim.py:830 | 0.15 | `current < 0.15` | local resource depletion threshold triggering move | C | arbitrary patch abandonment threshold |
| thermobox/sim.py:831 | 0.5 | `qty.sum(axis=1) > 0.5` | cargo threshold to offer trade | C | arbitrary trade threshold |
| thermobox/sim.py:831 | 0.3 | `0.3 + genes[:, G_TRUST]...` | baseline trade offer utility | C | arbitrary trade preference |
| thermobox/sim.py:831 | -20 | `np.where(qty..., ..., -20)` | unfeasible trade offer penalty | C | arbitrary penalty |
| thermobox/sim.py:832 | 0.1 | `u[:, A_ACCEPT] = u[:, A_OFFER] - 0.1` | trade acceptance discount relative to offer | C | arbitrary trade wedge |
| thermobox/sim.py:835 | 0.3 | `0.3 * (price_interest + trust)` | trust/price weight on trade offer | C | arbitrary social utility weight |
| thermobox/sim.py:836 | 0.3 | `0.3 * (price_interest + trust)` | trust/price weight on trade accept | C | arbitrary social utility weight |
| thermobox/sim.py:837 | 0.1 | `u[:, A_TELL] = 0.1 + genes[:, G_SOCIAL]` | baseline communication utility | C | arbitrary social utility |
| thermobox/sim.py:838 | 0.1 | `u[:, A_IMITATE] = 0.1 + learn_genes` | baseline imitation utility | C | arbitrary social learning utility |
| thermobox/sim.py:841 | 85 | `energy > 85 * self.cfg.base_metab` | energy threshold for study/investment | C | arbitrary investment surplus requirement |
| thermobox/sim.py:841 | 0.1 | `food > .1` | held food threshold for study/investment | C | arbitrary food buffer threshold |
| thermobox/sim.py:842 | 4 | `4 * discount * ...` | prospective knowledge value scale | C | arbitrary learning value multiplier |
| thermobox/sim.py:844 | -2 | `... - 2` | fixed cost penalty of study action | C | arbitrary investment penalty |
| thermobox/sim.py:844 | -30 | `np.where(..., ..., -30)` | unfeasible study utility penalty | C | arbitrary penalty |
| thermobox/sim.py:846 | 50 | `energy > 50 * self.cfg.base_metab` | energy threshold for chemical exploration | C | arbitrary exploration surplus requirement |
| thermobox/sim.py:846 | 2 | `qty.sum(axis=1) >= 2` | cargo quantity required to explore reactions | C | arbitrary reactant threshold |
| thermobox/sim.py:847 | 0.6 | `0.6 + learn_genes + risk_genes` | baseline chemical exploration utility | C | arbitrary exploration utility |
| thermobox/sim.py:847 | -20 | `np.where(..., ..., -20)` | unfeasible exploration utility penalty | C | arbitrary penalty |
| thermobox/sim.py:849 | 2 | `qty.sum(axis=1) >= 2` | cargo quantity required to perform reaction | C | arbitrary reactant threshold |
| thermobox/sim.py:849 | 12 | `energy > 12` | absolute energy threshold for reaction action | C | arbitrary hardcoded energy threshold |
| thermobox/sim.py:850 | 0.6 | `0.6 + learn_genes` | baseline reaction execution utility | C | arbitrary reaction utility |
| thermobox/sim.py:850 | -20 | `np.where(..., ..., -20)` | unfeasible reaction utility penalty | C | arbitrary penalty |
| thermobox/sim.py:852 | 55 | `energy[row] > 55 * self.cfg.base_metab` | energy threshold to execute preferred recipe | C | arbitrary recipe surplus requirement |
| thermobox/sim.py:853 | 5. | `min(5., value)` | ceiling on recipe value bonus | C | arbitrary utility bonus clamp |
| thermobox/sim.py:856 | 0.5 | `danger *= 0.5 + vigilance` | base danger weighting | C | arbitrary threat scaling intercept |
| thermobox/sim.py:863 | 0.4 | `0.4 * learn_genes[rows] * confidence[...]` | episodic memory reinforcement weight | C | arbitrary reinforcement weight |
| thermobox/sim.py:887 | 2 | `u[rows, A_STORE] += 2 * threat` | threat response weight on storage | C | arbitrary defensive reaction multiplier |
| thermobox/sim.py:891 | 4 | `4 * np.ceil(a['inv_qty'][jj].sum(axis=1) / 4)` | cargo observation quantization bin width | C | arbitrary perception coarseness |
| thermobox/sim.py:892 | 0.55 | `0.55 - .2 * vigilance[rows]` | base std dev of cargo perception noise | C | arbitrary perception noise intercept |
| thermobox/sim.py:892 | 0.2 | `... - .2 * vigilance[rows]` | vigilance reduction on cargo perception noise | C | arbitrary perception noise slope |
| thermobox/sim.py:893 | 0.5 | `-.5 * visibility_sd**2` | lognormal noise mean-correction | D | lognormal expectation formula E[exp(X)]=exp(mu+0.5*sigma^2) |
| thermobox/sim.py:895 | 0.5 | `np.maximum(0.5, np.max(predicted[rows], axis=1))` | default floor on perceived loot unit value | C | arbitrary valuation floor |
| thermobox/sim.py:898 | 0.5 | `0.5 + 1.5 * genes[rows, G_STRENGTH]` | base strength trait value | C | arbitrary trait formula intercept |
| thermobox/sim.py:898 | 1.5 | `... + 1.5 * genes[rows, G_STRENGTH]` | strength trait genetic range scale | C | arbitrary trait formula slope |
| thermobox/sim.py:899 | 1.3 | `rough_guard = 1.3 * ...` | defender guard advantage multiplier | C | arbitrary combat defense advantage |
| thermobox/sim.py:899 | 0.5 | `0.5 + 1.5 * np.round(...)` | victim perceived strength formula intercept | C | arbitrary combat evaluation intercept |
| thermobox/sim.py:899 | 1.5 | `... + 1.5 * np.round(...)` | victim perceived strength formula slope | C | arbitrary combat evaluation slope |
| thermobox/sim.py:899 | 255 | `a['genome'][jj, G_STRENGTH] / 255 * 4` | opponent genome byte normalization | P | uint8 genome representation depth |
| thermobox/sim.py:899 | 4 | `np.round(... * 4) / 4` | victim strength visual quantization steps | C | arbitrary perceptual quantization |
| thermobox/sim.py:900 | 0.25 | `.25 * (a['last_action'][jj] == A_STORE)` | guard bonus from victim store stance | C | arbitrary stance defense bonus |
| thermobox/sim.py:905 | 0.5 | `np.maximum(.5, .5 * (rough_guard + power))` | combat win logistic scale floor | C | arbitrary combat logistic temperature floor |
| thermobox/sim.py:905 | 0.5 | `.5 * (rough_guard + power)` | combat win logistic scale factor | C | arbitrary combat logistic temperature scale |
| thermobox/sim.py:906 | 0.4 | `.4 * silhouette` | estimated lootable fraction of victim cargo | C | arbitrary loot capture fraction |
| thermobox/sim.py:907 | 2 | `(1 - probability) * (2 + ...)` | base injury cost on combat defeat | C | arbitrary combat injury penalty intercept |
| thermobox/sim.py:907 | 4 | `... + 4 * (1 - risk_genes[rows])` | risk-aversion injury penalty scaling | C | arbitrary combat injury penalty slope |
| thermobox/sim.py:908 | 0.008 | `.008 * energy[rows]` | combat fatal loss discount on agent energy | C | arbitrary death risk penalty factor |
| thermobox/sim.py:909 | 2 | `2 * (.3 + hunger[rows]) * ...` | combat loot gain scaling multiplier | C | arbitrary combat utility multiplier |
| thermobox/sim.py:909 | 0.3 | `(.3 + hunger[rows])` | base appetite multiplier for combat gain | C | arbitrary combat utility intercept |
| thermobox/sim.py:909 | -0.7 | `... - .7 - injury_cost` | fixed combat effort / conflict penalty | C | arbitrary combat effort offset |
| thermobox/sim.py:910 | 8 | `(1 - a['health'][idx[rows]]) * 8` | combat deterrent penalty from existing injury | C | arbitrary health damage deterrent weight |
| thermobox/sim.py:911 | 0.1 | `room[rows] > .1` | inventory space required to seize | C | arbitrary space threshold |
| thermobox/sim.py:911 | -30 | `np.where(room > .1, gain + ..., -30)` | unfeasible seize action penalty | C | arbitrary penalty |
| thermobox/sim.py:913 | 0.35 | `0.35 + 0.4 * risk_genes[:, None]` | baseline action decision noise scale | C | arbitrary decision softmax temperature intercept |
| thermobox/sim.py:913 | 0.4 | `... + 0.4 * risk_genes[:, None]` | risk-attitude decision noise scale | C | arbitrary decision softmax temperature slope |
| thermobox/sim.py:929 | 8. | `qty=min(8., ...)` | max batch consumption action quantity | C | arbitrary meal batch limit |
| thermobox/sim.py:930 | 1e-9 | `max(1e-9, float(...))` | division-by-zero protection | D | numerical floating-point safety floor |
| thermobox/sim.py:937 | 2. | `qty=2.` | fixed batch scavenge quantity | C | arbitrary scavenge quantity |
| thermobox/sim.py:941 | 0.2 | `hunger[row] < 0.2` | satiety threshold enabling mineral foraging | C | arbitrary foraging threshold |
| thermobox/sim.py:941 | 0.6 | `self.rng.random() < 0.6` | mineral foraging probability when sated | C | arbitrary foraging probability |
| thermobox/sim.py:946 | 0.01 | `max(0.01, ...)` | minimum harvest batch quantity floor | C | arbitrary harvest minimum |
| thermobox/sim.py:947 | 8 | `min(8, estimate * 0.9)` | max harvest batch quantity ceiling | C | arbitrary harvest maximum |
| thermobox/sim.py:947 | 0.9 | `estimate * 0.9` | harvest proportion left for regrowth | C | arbitrary patch conservation fraction |
| thermobox/sim.py:951 | 0.55 | `knowledge.mem_write(..., .55, ...)` | memory confidence written for loot observation | C | arbitrary memory write confidence |

### Summary Counts (Part 1)
- **Class C (Conventions to replace):** 102
- **Class D (Derivable from physical/mathematical relations):** 3
- **Class P (World parameters / data representations):** 2
- **Total rows:** 107

### Top 5 C-rows shaping survival/starvation
1. **thermobox/sim.py:726 (`80` & `40`)**: `hunger = np.clip((80 * base_metab - energy) / (40 * base_metab), 0, 2)`. Controls hunger trigger threshold and slope; hunger directly scales utilities of CONSUME, HARVEST, MOVE, and SEIZE.
2. **thermobox/sim.py:796 (`2` & `-0.5`)**: `u[:, A_CONSUME] = np.where(food > 0.01, 2 * hunger * np.minimum(food, 24) - 0.5, -30)`. Dictates the eating utility; competing actions can starve an agent if consumption utility scaling is too weak relative to move/harvest penalties.
3. **thermobox/sim.py:798 (`0.15`, `2`, `-1`)**: `u[:, A_HARVEST] = np.where(..., (0.15 + 2 * hunger) * np.minimum(...) * plant_yield * discount - 1, -20)`. Balances local food collection vs moving away; failure to harvest before starving directly drives population crashes.
4. **thermobox/sim.py:829 (`3`, `-0.3`)**: `u[:, A_MOVE] = (1 + 3 * hunger) * improvement * discount**2 - 0.3`. The hunger-weighted movement pull determines whether starving agents flee depleted patches or spend remaining energy wandering toward stale memory coordinates.
5. **thermobox/sim.py:751 / 929 (`8`)**: `np.minimum(qty, 8)` / `qty=min(8., ...)`. Hard limits the single-tick nutritional intake, bounding maximum possible energy recovery per tick regardless of held reserves.



## Part 2: Action Resolution, Metabolism, Births, Deaths, Spoilage (thermobox/sim.py)

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/sim.py:27 | 0.2 | `.2 + 1.8 * ...` | base learning rate in sensory kernel | C | arbitrary learning rate intercept |
| thermobox/sim.py:27 | 1.8 | `... + 1.8 * float(genome[...]) / 255` | learning rate range scale | C | arbitrary learning rate slope |
| thermobox/sim.py:27 | 255 | `float(genome[i, G_LEARN]) / 255` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/sim.py:31 | 0.08 | `lr = np.float32(.08 * learn / (1 + norm))` | SGD learning rate scale | C | arbitrary learning step size |
| thermobox/sim.py:35 | 255 | `float(genome[i, G_MEMCAP]) / 255` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/sim.py:37 | 0.08 | `rng.normal(0, .08 + .2 * ...)` | base sensory property observation noise std dev | C | arbitrary measurement noise floor |
| thermobox/sim.py:37 | 0.2 | `.2 * (1 - attention)` | inattention observation noise penalty scale | C | arbitrary attention error slope |
| thermobox/sim.py:37 | 0.1 | `max(.1, abs(float(props[prop])))` | relative noise property magnitude floor | C | arbitrary noise floor |
| thermobox/sim.py:76 | 1e-9 | `remaining if remaining > 1e-9 else 0.0` | inventory spoilage rounding threshold | D | floating-point zero tolerance |
| thermobox/sim.py:120 | 1e-9 | `remaining if remaining > 1e-9 else 0.0` | inventory spoilage rounding threshold | D | floating-point zero tolerance |
| thermobox/sim.py:164 | 255.0 | `float(genome[i, G_SOCIAL]) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/sim.py:166 | 0.1 | `rng.random() < social * 0.1` | spontaneous social communication probability scale | C | arbitrary social interaction frequency |
| thermobox/sim.py:178 | 255.0 | `float(genome[receiver, G_TRUST]) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/sim.py:179 | 0.2 | `lie = 0.2 * (float(genome[sender...` | maximum deception probability scale | C | arbitrary deception factor |
| thermobox/sim.py:179 | 255.0 | `genome / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/sim.py:186 | 0.6 | `trust * 0.6` | confidence discount on learned episodic memory | C | arbitrary social memory confidence discount |
| thermobox/sim.py:195 | 0.6 | `strongest * trust * 0.6` | confidence discount on copied recipe memory | C | arbitrary recipe confidence discount |
| thermobox/sim.py:199 | 0.15 | `rng.random() < social * 0.15` | repository query/publish interaction probability scale | C | arbitrary repository access frequency |
| thermobox/sim.py:201 | 32 | `tick % 32 == ids[i] % 32` | staggered periodic memory compression cadence | C | arbitrary compression period |
| thermobox/sim.py:605 | 0.01 | `rates[cid] = np.exp(-0.01 / (0.1 + stability))` | base inventory spoilage decay rate | C | arbitrary spoilage rate scaling |
| thermobox/sim.py:605 | 0.1 | `0.1 + stability` | stability denominator offset in spoilage rate | C | arbitrary stability smoothing constant |
| thermobox/sim.py:647 | 0.01 | `rates[int(cid)] = np.exp(-0.01 / (0.1 + stability))` | base inventory spoilage decay rate (formation mode) | C | arbitrary spoilage rate scaling |
| thermobox/sim.py:647 | 0.1 | `0.1 + stability` | stability denominator offset in spoilage rate (formation mode) | C | arbitrary stability smoothing constant |
| thermobox/sim.py:669 | 1e-9 | `remaining <= 1e-9` | inventory spoilage zero cutoff | D | floating-point zero tolerance |
| thermobox/sim.py:972 | 0.05 | `cargo.get(c, 0) > .05` | reactant threshold for candidate reaction evaluation | C | arbitrary minimum chemical reactant threshold |
| thermobox/sim.py:985 | 1.0 | `(1.0 if explore else 0.4) * complexity` | complexity heuristic weight in exploration utility | C | arbitrary chemical novelty weight |
| thermobox/sim.py:985 | 0.4 | `(1.0 if explore else 0.4) * complexity` | complexity heuristic weight in reaction utility | C | arbitrary chemical novelty weight |
| thermobox/sim.py:986 | 0.5 | `self.rng.gumbel() * .5` | Gumbel decision noise scale in reaction choice | C | arbitrary reaction exploration temperature |
| thermobox/sim.py:990 | 0.5 | `self._pay(i, 0.5 * self.cfg.base_metab)` | metabolic energy fee for chemical exploration | C | arbitrary exploration cost penalty |
| thermobox/sim.py:993 | 0.05 | `extent <= .05` | minimum reaction extent required to execute | C | arbitrary stoichiometric threshold |
| thermobox/sim.py:1001 | 0.05 | `cargo[c] >= .05` | spare cargo quantity required to test as catalyst | C | arbitrary catalyst threshold |
| thermobox/sim.py:1005 | 0.5 | `barrier = rxn.barrier * (.5 if catalyzed else 1.)` | catalyzed activation barrier reduction factor | C | arbitrary catalysis efficiency factor |
| thermobox/sim.py:1006 | 0.5 | `+ (0.5 if explore else 0)` | exploration activation energy surcharge | C | arbitrary exploration energy premium |
| thermobox/sim.py:1010 | 45 | `free - 45*self.cfg.base_metab` | protected baseline energy reserve floor | C | arbitrary energy reserve buffer |
| thermobox/sim.py:1013 | 1e-9 | `needed > 1e-9` | reaction fuel payment tolerance threshold | D | floating-point zero tolerance |
| thermobox/sim.py:1019 | 0.65 | `work = .65*self.chem.exergy_value(c)` | fuel chemical exergy to mechanical work conversion efficiency | C | arbitrary thermodynamic efficiency |
| thermobox/sim.py:1025 | 1e-6 | `needed > 1e-6` | unpaid energy tolerance before aborting reaction | D | floating-point numerical threshold |
| thermobox/sim.py:1068 | 0.15 | `.15 * max(1, abs(rxn.dG))` | relative error noise std dev on observed reaction dG | C | arbitrary measurement error scale |
| thermobox/sim.py:1068 | 1 | `max(1, abs(rxn.dG))` | dG magnitude floor for relative noise | C | arbitrary measurement noise floor |
| thermobox/sim.py:1069 | -0.005 | `self.rng.lognormal(-.005, .1)` | lognormal observation bias on reaction energy cost | C | arbitrary sensory cost bias |
| thermobox/sim.py:1069 | 0.1 | `self.rng.lognormal(-.005, .1)` | lognormal observation std dev on reaction energy cost | C | arbitrary sensory cost error |
| thermobox/sim.py:1071 | 0.65 | `knowledge.mem_write(..., .65, self.tick)` | memory confidence written for discovered recipe | C | arbitrary recipe memory confidence |
| thermobox/sim.py:1099 | 0.05 | `cargo.get(c, 0) > .05` | reactant threshold for candidate reaction evaluation (formation mode) | C | arbitrary minimum chemical reactant threshold |
| thermobox/sim.py:1109 | 8 | `np.empty((0, 8))` | chemical compound structural feature dimension | P | fixed feature vector dimensionality |
| thermobox/sim.py:1117 | 1.0 | `(1.0 if explore else 0.4) * complexity` | complexity heuristic weight in exploration (formation mode) | C | arbitrary chemical novelty weight |
| thermobox/sim.py:1117 | 0.4 | `(1.0 if explore else 0.4) * complexity` | complexity heuristic weight in reaction (formation mode) | C | arbitrary chemical novelty weight |
| thermobox/sim.py:1118 | 0.5 | `self.rng.gumbel() * .5` | Gumbel noise scale in reaction choice (formation mode) | C | arbitrary reaction exploration temperature |
| thermobox/sim.py:1123 | 0.05 | `extent <= .05` | minimum reaction extent required to execute (formation mode) | C | arbitrary stoichiometric threshold |
| thermobox/sim.py:1124 | 0.05 | `cargo[c] >= .05` | spare cargo quantity required for catalyst test (formation mode) | C | arbitrary catalyst threshold |
| thermobox/sim.py:1128 | 0.5 | `rxn.barrier * (.5 if catalyzed else 1.)` | catalyzed activation barrier reduction factor (formation mode) | C | arbitrary catalysis efficiency factor |
| thermobox/sim.py:1131 | 0.5 | `+ (0.5 if explore else 0)` | exploration activation energy surcharge (formation mode) | C | arbitrary exploration energy premium |
| thermobox/sim.py:1133 | 0.05 | `cargo.get(catalyst, 0) < .05` | catalyst minimum presence threshold (formation mode) | C | arbitrary catalyst presence threshold |
| thermobox/sim.py:1137 | 0.5 | `+ (0.5 if explore else 0)` | uncatalyzed exploration energy surcharge (formation mode) | C | arbitrary exploration energy premium |
| thermobox/sim.py:1139 | 1e-9 | `free < energy - 1e-9` | payment tolerance threshold | D | floating-point numerical threshold |
| thermobox/sim.py:1145 | 0.5 | `0.5 / extent if explore else 0.0` | exploration work surcharge per unit extent | C | arbitrary exploration work rate |
| thermobox/sim.py:1192 | 0.15 | `.15 * max(1, abs(rxn.dG))` | relative error noise std dev on observed reaction dG | C | arbitrary measurement error scale |
| thermobox/sim.py:1192 | 1 | `max(1, abs(rxn.dG))` | dG magnitude floor for relative noise | C | arbitrary measurement noise floor |
| thermobox/sim.py:1193 | -0.005 | `self.rng.lognormal(-.005, .1)` | lognormal observation bias on reaction energy cost | C | arbitrary sensory cost bias |
| thermobox/sim.py:1193 | 0.1 | `self.rng.lognormal(-.005, .1)` | lognormal observation std dev on reaction energy cost | C | arbitrary sensory cost error |
| thermobox/sim.py:1195 | 0.65 | `knowledge.mem_write(..., .65, self.tick)` | memory confidence written for discovered recipe | C | arbitrary recipe memory confidence |
| thermobox/sim.py:1218 | 2 | `cost = 2 * self.cfg.base_metab` | energy cost of study/invest action | C | arbitrary investment cost multiplier |
| thermobox/sim.py:1223 | 2 | `range(2)` | number of property study sensor trials per invest action | C | arbitrary study trial repetition count |
| thermobox/sim.py:1245 | 8 | `qty = float(d.get("qty", 8))` | default consumption action intake quantity | C | arbitrary meal intake limit |
| thermobox/sim.py:1258 | 0.95 | `min(0.95, ...)` | maximum digestive assimilation efficiency ceiling | C | arbitrary physiological upper bound |
| thermobox/sim.py:1258 | 0.8 | `0.8 * self._trait("assim", ...)` | base genetic scaling on digestive assimilation efficiency | C | arbitrary assimilation trait slope |
| thermobox/sim.py:1279 | 8 | `qty = float(d.get("qty", 8))` | default consumption action intake quantity (formation mode) | C | arbitrary meal intake limit |
| thermobox/sim.py:1312 | 1e-9 | `free < need - 1e-9` | digestive work payment tolerance threshold | D | floating-point numerical threshold |
| thermobox/sim.py:1335 | 0.95 | `min(0.95, ...)` | maximum digestive assimilation efficiency ceiling (formation mode) | C | arbitrary physiological upper bound |
| thermobox/sim.py:1335 | 0.8 | `0.8 * self._trait("assim", ...)` | base genetic scaling on assimilation efficiency (formation mode) | C | arbitrary assimilation trait slope |
| thermobox/sim.py:1470 | 50 | `self.messages[-50:]` | message log circular buffer retention size | P | debug/UI message buffer capacity |
| thermobox/sim.py:1472 | 8 | `(int(a["y"][i]) // 8) * ...` | spatial repository grid tile dimension | P | world spatial partitioning parameter |
| thermobox/sim.py:1479 | 0.9 | `conf * 0.9` | memory confidence retention fraction from repository | C | arbitrary knowledge decay on retrieval |
| thermobox/sim.py:1628 | 0.1 | `self._pay(i, 0.1 * self.cfg.base_metab * mult)` | metabolic energy cost of movement action | C | arbitrary movement cost factor |
| thermobox/sim.py:1638 | 8 | `float(d.get("qty", 8))` | default harvest action batch quantity | C | arbitrary harvest intake limit |
| thermobox/sim.py:1650 | 0.35 | `0.35 * genetics.trait(a["genome"][i], G_CARRY)` | inventory capacity fraction ceiling for non-food minerals | C | arbitrary mineral carry capacity quota |
| thermobox/sim.py:1717 | 1 | `min(1, float(a["health"][i]) + 0.003)` | health upper bound | P | normalized maximum health bound |
| thermobox/sim.py:1717 | 0.003 | `float(a["health"][i]) + 0.003` | health recovery rate per resting/storing tick | C | arbitrary healing rate |
| thermobox/sim.py:1721 | 255 | `genome = a["genome"][alive].astype(np.float64) / 255` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/sim.py:1737 | 0.0005 | `0.0005 * exposure` | health damage rate per unit toxic waste exposure | C | arbitrary toxicity health penalty |
| thermobox/sim.py:1740 | 0.7 | `0.7 + 0.6 * genome[:, G_METAB]` | base metabolic rate intercept | C | arbitrary basal metabolic rate |
| thermobox/sim.py:1740 | 0.6 | `... + 0.6 * genome[:, G_METAB]` | genetic scaling slope on metabolic rate | C | arbitrary metabolism trait range |
| thermobox/sim.py:1741 | 0.1 | `0.1 * exposure` | metabolic energy cost of detoxifying waste exposure | C | arbitrary toxic metabolic overhead |
| thermobox/sim.py:1742 | 0.002 | `.002 * np.maximum(...)` | quadratic reserve drag / wealth tax rate on high energy | C | arbitrary energy surplus drag rate |
| thermobox/sim.py:1742 | 80 | `energy - 80 * self.cfg.base_metab` | energy threshold above which reserve drag tax is levied | C | arbitrary energy tax threshold |
| thermobox/sim.py:1747 | 0.7 | `0.7 + 0.6 * genome[:, G_METAB]` | base metabolic rate intercept (skip_tox branch) | C | arbitrary basal metabolic rate |
| thermobox/sim.py:1747 | 0.6 | `... + 0.6 * genome[:, G_METAB]` | genetic scaling slope on metabolic rate (skip_tox branch) | C | arbitrary metabolism trait range |
| thermobox/sim.py:1749 | 0.002 | `.002 * np.maximum(...)` | reserve drag tax rate on high energy (skip_tox branch) | C | arbitrary energy surplus drag rate |
| thermobox/sim.py:1749 | 80 | `energy - 80 * self.cfg.base_metab` | energy threshold for reserve drag tax (skip_tox branch) | C | arbitrary energy tax threshold |
| thermobox/sim.py:1754 | 0.1 | `cost = 0.1 * exposure` | metabolic detoxification cost (skip_metab branch) | C | arbitrary toxic metabolic overhead |
| thermobox/sim.py:1759 | 0.99 | `a["sat"][alive] *= 0.99` | nutrient satiety persistence decay factor per tick | C | arbitrary satiety half-life |
| thermobox/sim.py:1765 | 50 | `self.cfg.ticks_per_day * 50 * ...` | base lifespan scaling in days | C | arbitrary maximum life expectancy |
| thermobox/sim.py:1765 | 0.6 | `0.6 + genome[:, G_LONGEV]` | genetic lifespan trait intercept | C | arbitrary longevity intercept |
| thermobox/sim.py:1770 | 6 | `((a["age_ticks"][alive] + 1) / lifespans) ** 6` | Weibull mortality hazard curve shape exponent | C | arbitrary senescence acceleration exponent |
| thermobox/sim.py:1784 | 55 | `a["energy"][alive] > 55 * self.cfg.base_metab` | energy surplus required to unlock reproduction | C | arbitrary reproductive threshold |
| thermobox/sim.py:1785 | 4 | `a["age_ticks"][alive] >= 4 * self.cfg.ticks_per_day` | minimum age in days required for reproductive maturity | C | arbitrary sexual maturity threshold |
| thermobox/sim.py:1789 | 0.006 | `0.006 * genetics.trait(a["genome"][i], G_FECUND)` | base reproduction probability per eligible tick | C | arbitrary birth rate scaling |
| thermobox/sim.py:1923 | 55 | `self.rng.uniform(55, 85)` | minimum initial energy multiplier at spawn | C | arbitrary starting energy floor |
| thermobox/sim.py:1923 | 85 | `self.rng.uniform(55, 85)` | maximum initial energy multiplier at spawn | C | arbitrary starting energy ceiling |
| thermobox/sim.py:1925 | 16 | `self.rng.triangular(16, 128, 240, N_GENES)` | lower bound for random genome initialization | C | arbitrary genetic prior lower bound |
| thermobox/sim.py:1925 | 128 | `self.rng.triangular(16, 128, 240, N_GENES)` | mode for random genome initialization | C | arbitrary genetic prior mode |
| thermobox/sim.py:1925 | 240 | `self.rng.triangular(16, 128, 240, N_GENES)` | upper bound for random genome initialization | C | arbitrary genetic prior upper bound |
| thermobox/sim.py:1928 | 1 | `self.a["l2_b"][i, P_ENERGY_YIELD] = 1` | initial neural prior bias on energy yield | C | arbitrary default belief bias |
| thermobox/sim.py:1929 | 0.5 | `self.a["l2_b"][i, P_NUTRITION] = 0.5` | initial neural prior bias on nutrition | C | arbitrary default belief bias |
| thermobox/sim.py:1935 | 80 | `energy_lt: 80 * self.cfg.base_metab` | player hunger rule energy threshold | C | arbitrary rule threshold |
| thermobox/sim.py:1936 | 8 | `qty: 8` | player consumption rule meal quantity | C | arbitrary meal batch limit |
| thermobox/sim.py:1937 | 80 | `energy_lt: 80 * self.cfg.base_metab` | player harvest rule energy threshold | C | arbitrary rule threshold |
| thermobox/sim.py:1939 | 0.9 | `health_lt: .9` | player resting rule health threshold | C | arbitrary rest threshold |
| thermobox/sim.py:1963 | 0.01 | `> 0.01` | player inventory presence check threshold | C | arbitrary presence cutoff |
| thermobox/sim.py:1966 | 30 | `30 * self.cfg.base_metab` | player 'hungry' condition threshold | C | arbitrary hunger threshold |
| thermobox/sim.py:1996 | 4 | `meal(c) >= 4` | player target cell edible food quantity threshold | C | arbitrary patch value threshold |
| thermobox/sim.py:2000 | 4 | `here_meal >= 4` | player current cell harvest satisfaction threshold | C | arbitrary local stay threshold |

### Summary Counts (Part 2)
- **Class C (Conventions to replace):** 94
- **Class D (Derivable from physical/mathematical relations):** 7
- **Class P (World parameters / data representations):** 10
- **Total rows:** 111

### Top 5 C-rows shaping survival/starvation
1. **thermobox/sim.py:1740 (`0.7` & `0.6`)**: `cost = (self.cfg.base_metab * (0.7 + 0.6 * genome[:, G_METAB]) ...)`. Base metabolic cost burned by every live agent on every tick; directly sets the baseline clock ticking down to zero energy and starvation.
2. **thermobox/sim.py:1258 / 1335 (`0.95` & `0.8`)**: `efficiency = min(0.95, 0.8 * trait(assim))`. Bounds the conversion fraction of ingested food exergy into usable agent free energy, setting the net energy gain per meal against metabolic drain.
3. **thermobox/sim.py:605 / 647 (`0.01` & `0.1`)**: `rates[cid] = np.exp(-0.01 / (0.1 + stability))`. Dictates exponential decay of carried food into waste; if inventory spoilage outpaces consumption frequency, agents starve despite harvesting abundant food.
4. **thermobox/sim.py:1784 (`55`)**: `fertile = alive[(a["energy"][alive] > 55 * self.cfg.base_metab) & ...]`. Minimum energy gate for reproduction; if population energy drops below 55 * base_metab, replacement births cease completely and populations collapse.
5. **thermobox/sim.py:1742 (`0.002` & `80`)**: `.002 * np.maximum(0, energy - 80 * base_metab)`. Imposes an escalating wealth tax/dissipation on energy surpluses over 80 * base_metab, preventing individuals from accumulating large energy reserves to survive extended famines.



## Part 3: Ecology and World Layers

### thermobox/ecology.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/ecology.py:129 | 0.025 | `self.regrowth_rate = 0.025` | mineral regrowth rate per tick | C | arbitrary replenishment rate |
| thermobox/ecology.py:130 | 1e-6 | `self.seed_rate = 1e-6` | spontaneous mineral seeding rate | C | arbitrary spontaneous replenishment floor |
| thermobox/ecology.py:131 | 0.12 | `self.diffusion_rate = 0.12` | spatial waste diffusion rate | C | arbitrary transport coefficient |
| thermobox/ecology.py:132 | 4.0 | `self.sunlight = 4.0` | solar exergy influx per cell per tick | P | environmental solar flux parameter |
| thermobox/ecology.py:141 | 4 | `for _ in range(4):` | terrain field smoothing iterations | P | field smoothing depth parameter |
| thermobox/ecology.py:144 | 5.0 | `... / 5.0` | 5-point smoothing filter normalization | D | arithmetic average of center and 4 neighbors |
| thermobox/ecology.py:146 | 40.0 | `40.0 * abundance * (0.2 + 1.6 * field)` | base element carrying capacity scaling | P | world elemental abundance scale |
| thermobox/ecology.py:146 | 0.2 | `0.2 + 1.6 * field` | spatial capacity variation base offset | C | arbitrary capacity floor |
| thermobox/ecology.py:146 | 1.6 | `0.2 + 1.6 * field` | spatial capacity variation slope | C | arbitrary spatial variation amplitude |
| thermobox/ecology.py:148 | 0.7 | `self.stock = (0.7 * self.cap).astype(np.float32)` | initial mineral stock fraction of capacity | C | arbitrary initial resource fraction |
| thermobox/ecology.py:149 | 3 | `np.minimum(3, (field.mean(axis=2) * 4).astype(np.int8))` | terrain category maximum clamp | P | terrain category count ceiling |
| thermobox/ecology.py:149 | 4 | `field.mean(axis=2) * 4` | terrain category classification scale | P | terrain category binning scale |
| thermobox/ecology.py:156 | 0.02 | `0.02 * self.cap[:, self.food_element]` | initial plant biomass fraction of capacity | C | arbitrary initial plant population |
| thermobox/ecology.py:157 | 0.002 | `0.002 * self.cap[:, self.food_element]` | initial grazer biomass fraction of capacity | C | arbitrary initial grazer population |
| thermobox/ecology.py:305 | 0.98 | `rate, barrier = -np.log(.98), 0.1` | elemental waste retention factor per tick | C | arbitrary 2% per tick elemental recycling loss |
| thermobox/ecology.py:305 | 0.1 | `rate, barrier = -np.log(.98), 0.1` | elemental waste weathering activation barrier | C | arbitrary activation energy barrier |
| thermobox/ecology.py:308 | 0.0002 | `rate = .0002 + .0004 / (.1 + stability)` | compound weathering base rate intercept | C | arbitrary dissolution rate intercept |
| thermobox/ecology.py:308 | 0.0004 | `.0004 / (.1 + stability)` | compound weathering rate stability scaling | C | arbitrary stability sensitivity |
| thermobox/ecology.py:308 | 0.1 | `.1 + stability` | compound weathering rate stability offset | C | arbitrary stability divisor offset |
| thermobox/ecology.py:313 | -80 | `np.clip(..., -80, 8)` | Arrhenius temperature factor lower clamp | D | floating-point exp underflow safety bound |
| thermobox/ecology.py:313 | 8 | `np.clip(..., -80, 8)` | Arrhenius temperature factor upper clamp | D | floating-point exp overflow safety bound |
| thermobox/ecology.py:372 | 0.1 | `np.maximum(0.1, 0.8 * self.cap[:, self.food_element])` | minimum plant carrying capacity floor | C | arbitrary carrying capacity floor |
| thermobox/ecology.py:372 | 0.8 | `0.8 * self.cap[:, self.food_element]` | plant carrying capacity fraction of mineral capacity | C | arbitrary carrying capacity fraction |
| thermobox/ecology.py:373 | 0.16 | `0.16 * p * (1 - p / capacity)` | plant logistic intrinsic growth rate | C | arbitrary plant reproduction rate |
| thermobox/ecology.py:373 | 0.002 | `... + 0.002 * capacity` | spontaneous plant germination / seed rain flux | C | arbitrary spontaneous plant regrowth rate |
| thermobox/ecology.py:385 | 0.32 | `0.32 * self.sunlight / exergy / (1 + 0.025 * load)` | photosynthetic solar energy conversion efficiency | C | arbitrary photosynthetic conversion efficiency |
| thermobox/ecology.py:385 | 0.025 | `1 + 0.025 * load` | toxic waste inhibition sensitivity on plant growth | C | arbitrary toxic suppression coefficient |
| thermobox/ecology.py:386 | 2 | `nutrient / 2` | plant growth stoichiometry from nutrient stock | D | homodimer food molecule contains 2 atoms |
| thermobox/ecology.py:389 | 0.02 | `np.minimum(p, 0.02 * p * g)` | grazer herbivory predation rate | C | arbitrary Lotka-Volterra predation coefficient |
| thermobox/ecology.py:390 | 0.025 | `np.minimum(g, 0.025 * g)` | grazer natural mortality rate | C | arbitrary grazer death rate |
| thermobox/ecology.py:392 | 0.6 | `g += 0.6 * eaten - died` | grazer trophic assimilation efficiency | C | arbitrary biomass conversion efficiency |
| thermobox/ecology.py:393 | 0.4 | `nutrient += 2 * (0.4 * eaten + died)` | unassimilated grazing fraction recycled to nutrient | D | 1 - 0.6 assimilation efficiency |
| thermobox/ecology.py:538 | 0.05 | `q >= 0.05` | minimum reactant waste quantity threshold | C | arbitrary chemical reaction reactant threshold |
| thermobox/ecology.py:546 | 2.0 | `available = min(2.0, float(self.stock[cell, dissolved]))` | maximum dissolved mineral participating in waste reaction | C | arbitrary mineral reactant intake limit |
| thermobox/ecology.py:551 | 4 | `join_trials=4` | candidate reaction combinatorial search trials | P | reaction search budget parameter |
| thermobox/ecology.py:562 | 0.5 | `barrier = rxn.barrier * (.5 if catalyst is not None else 1.)` | catalytic barrier reduction factor | C | arbitrary catalytic efficiency multiplier |
| thermobox/ecology.py:566 | 1e-6 | `extent <= 1e-6` | minimum reaction extent threshold | D | floating-point significance cutoff |
| thermobox/ecology.py:692 | 0.02 | `fraction = .02` | mineral waste recycling rate to stock | C | arbitrary elemental waste recycling fraction |

### thermobox/world_geo.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_geo.py:56 | 1000 | `rng = np.random.default_rng(cfg.seed + 1000)` | PRNG seed offset for terrain generation | P | seed offset parameter |
| thermobox/world_geo.py:78 | 0.35 | `BIOME_DESERT: 0.35` | desert biome habitability multiplier | C | arbitrary biome capacity weight |
| thermobox/world_geo.py:80 | 1.25 | `BIOME_FOREST: 1.25` | forest biome habitability multiplier | C | arbitrary biome capacity weight |
| thermobox/world_geo.py:81 | 0.45 | `BIOME_TUNDRA: 0.45` | tundra biome habitability multiplier | C | arbitrary biome capacity weight |
| thermobox/world_geo.py:82 | 0.4 | `BIOME_MOUNTAIN: 0.4` | mountain biome habitability multiplier | C | arbitrary biome capacity weight |
| thermobox/world_geo.py:83 | 1.1 | `BIOME_WETLAND: 1.1` | wetland biome habitability multiplier | C | arbitrary biome capacity weight |
| thermobox/world_geo.py:89 | 0.4 | `m_hab = 0.4 + 0.6 * moisture` | moisture habitability intercept | C | arbitrary moisture habitability floor |
| thermobox/world_geo.py:89 | 0.6 | `... + 0.6 * moisture` | moisture habitability slope | C | arbitrary moisture sensitivity slope |
| thermobox/world_geo.py:90 | 1.5 | `1.0 - 1.5 * ((temperature - 0.5) ** 2)` | thermal habitability curvature penalty | C | arbitrary temperature penalty factor |
| thermobox/world_geo.py:90 | 0.5 | `(temperature - 0.5) ** 2` | optimal habitability temperature center | C | arbitrary optimal temperature center |
| thermobox/world_geo.py:90 | 0.25 | `np.clip(..., 0.25, 1.0)` | minimum thermal habitability floor | C | arbitrary habitability floor |
| thermobox/world_geo.py:105 | 20.0 | `self.sim.eco.cap[land_mask] += (minerals_flat[land_mask] * 20.0)` | mineral richness boost to cell capacity | C | arbitrary mineral enrichment multiplier |
| thermobox/world_geo.py:192 | 0.5 | `0.5 * float(roughness[yi0, xi0] + roughness[yi1, xi1])` | average roughness across movement step | D | arithmetic mean of endpoint roughness |
| thermobox/world_geo.py:193 | 0.5 | `0.5 * float(river[yi0, xi0] + river[yi1, xi1])` | average river presence across movement step | D | arithmetic mean of endpoint river flags |
| thermobox/world_geo.py:195 | 0.5 | `path_discount = 1.0 / (1.0 + 0.5 * riv_val + 0.3 * cst_val)` | river path movement cost discount weight | C | arbitrary river movement bonus |
| thermobox/world_geo.py:195 | 0.3 | `... + 0.3 * cst_val` | coast path movement cost discount weight | C | arbitrary coastal movement bonus |
| thermobox/world_geo.py:196 | 0.1 | `load_penalty = 1.0 + 0.1 * max(0.0, float(load_arr[i])) * avg_r` | carried load and roughness movement penalty scale | C | arbitrary load friction factor |

### thermobox/world_mod.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_mod.py:28 | 0.0006 | `wear_k: float = 0.0006` | wear accumulation rate constant per unit stress | C | arbitrary wear accumulation scaling |
| thermobox/world_mod.py:29 | 0.08 | `recovery_rate: float = 0.08` | biological wear recovery rate per tick | C | arbitrary tissue repair rate |
| thermobox/world_mod.py:58 | 80.0 | `target = 80.0 * float(self.sim.cfg.base_metab)` | energy threshold baseline for hunger stress | C | arbitrary hunger baseline multiple |
| thermobox/world_mod.py:64 | 255.0 | `genome = self.sim.a["genome"][idx_arr].astype(np.float32) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_mod.py:66 | 50.0 | `lifespan = float(self.sim.cfg.ticks_per_day) * 50.0 * (0.6 + longev)` | baseline lifespan in days | C | arbitrary species lifespan scaling |
| thermobox/world_mod.py:66 | 0.6 | `0.6 + longev` | genetic longevity multiplier base offset | C | arbitrary longevity intercept |
| thermobox/world_mod.py:97 | 0.5 | `skill = np.full(n, 0.5, dtype=np.float32)` | fallback agent competence level | C | arbitrary competence baseline |
| thermobox/world_mod.py:135 | 80.0 | `target = 80.0 * float(self.sim.cfg.base_metab)` | energy target for hunger stress accumulator | C | arbitrary hunger baseline multiple |
| thermobox/world_mod.py:157 | 255.0 | `genome = self.sim.a["genome"][alive_idx].astype(np.float32) / 255.0` | genome byte normalization | P | uint8 genome representation depth |

### thermobox/world_matter.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_matter.py:33 | 0.02 | `decay_rate: float = 0.02` | base decay rate of deposited cell matter per tick | C | arbitrary infrastructure decay rate |
| thermobox/world_matter.py:37 | 4 | `np.full((self.C, 4), -1, dtype=np.int32)` | cell matter storage slot capacity | P | cell storage slot count parameter |
| thermobox/world_matter.py:109 | 1e-9 | `rem <= 1e-9` | floating-point zero residue threshold | D | numerical floating point comparison bound |
| thermobox/world_matter.py:129 | 0.05 | `noise = self.sim.rng.normal(0.0, 0.05, size=PROP_DIM)` | property perception noise standard deviation | C | arbitrary perception noise magnitude |
| thermobox/world_matter.py:292 | 0.5 | `stable_mask = car_props[:, P_STABILITY] > 0.5` | stability threshold to qualify matter as container | C | arbitrary container classification threshold |
| thermobox/world_matter.py:386 | 0.95 | `self.traffic *= 0.95` | cell traffic memory decay factor per tick | C | arbitrary traffic persistence half-life |
| thermobox/world_matter.py:403 | 10.0 | `tr_factor = tr / 10.0` | cell traffic normalization denominator | C | arbitrary traffic scaling denominator |
| thermobox/world_matter.py:420 | 0.05 | `b_energy > 0.05` | energy yield threshold for valuing deposited matter | C | arbitrary nutritional valuation threshold |
| thermobox/world_matter.py:421 | 2.0 | `item_val = (b_energy * 2.0 + b_nutr) * min(qty, 8.0) * (1.0 - 0.5 * spoil)` | energy vs nutrition valuation weight | C | arbitrary nutritional preference weight |
| thermobox/world_matter.py:421 | 8.0 | `min(qty, 8.0)` | maximum pickup evaluation quantity batch | C | arbitrary pickup batch ceiling |
| thermobox/world_matter.py:421 | 0.5 | `1.0 - 0.5 * spoil` | spoilage discount penalty on matter pickup value | C | arbitrary spoilage discounting factor |
| thermobox/world_matter.py:423 | 0.05 | `item_val = 0.05` | baseline valuation for non-energetic matter | C | arbitrary matter valuation floor |
| thermobox/world_matter.py:425 | 0.25 | `carry_cost = 0.25 * float(np.log1p(min(qty, 8.0) * b_dens))` | inventory carry load cost scaling factor | C | arbitrary burden penalty weight |
| thermobox/world_matter.py:426 | 0.7 | `road_cost = 0.7 * tr_factor` | opportunity cost of removing road matter under traffic | C | arbitrary infrastructure preservation weight |
| thermobox/world_matter.py:465 | 8.0 | `dep_qty = qty if act == A_STORE else min(qty, 8.0)` | maximum deposit evaluation quantity batch | C | arbitrary deposit batch ceiling |
| thermobox/world_matter.py:470 | 2.0 | `np.array([max(dep_qty, 2.0)], dtype=np.float32)` | minimum quantity for road effect evaluation | C | arbitrary minimum road test quantity |
| thermobox/world_matter.py:475 | 0.25 | `carry_reduction = 0.25 * float(np.log1p(dep_qty * b_dens))` | inventory carry relief benefit scaling | C | arbitrary relief benefit weight |
| thermobox/world_matter.py:478 | 0.05 | `b_energy > 0.05` | energy yield threshold for cargo retention value | C | arbitrary cargo retention threshold |
| thermobox/world_matter.py:479 | 2.0 | `keep_val = (b_energy * 2.0 + b_nutr) * dep_qty * (1.0 - 0.5 * spoil)` | energy vs nutrition retention valuation weight | C | arbitrary retention preference weight |
| thermobox/world_matter.py:479 | 0.5 | `1.0 - 0.5 * spoil` | spoilage discount on cargo retention valuation | C | arbitrary spoilage discounting factor |
| thermobox/world_matter.py:481 | 0.1 | `keep_val = 0.1` | default cargo retention value for inert matter | C | arbitrary cargo retention value floor |
| thermobox/world_matter.py:483 | -0.8 | `gain = benefit_reduction - keep_val - 0.8` | transaction cost hurdle to deposit matter | C | arbitrary deposit friction hurdle |
| thermobox/world_matter.py:490 | -20.0 | `np.clip(best_gain, -20.0, 20.0)` | sigmoid logit clipping bounds | D | numerical overflow protection for exp |

### thermobox/world_social.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_social.py:64 | 0.5 | `is_m = rng.random(n) < 0.5` | 50/50 Mendelian sex allocation probability | D | chromosomal Mendelian segregation |
| thermobox/world_social.py:69 | 0.05 | `noise = rng.normal(0.0, 0.05, size=(n, sexgen.STYLE_DIM))` | initial expression style diversity noise | C | arbitrary behavioral noise standard deviation |
| thermobox/world_social.py:72 | 0.5 | `self.competence[:] = 0.5` | initial baseline agent competence | C | arbitrary competence baseline |
| thermobox/world_social.py:96 | 0.1 | `social.update_competence(..., rate=0.1)` | competence learning rate from harvest outcomes | C | arbitrary skill acquisition rate |
| thermobox/world_social.py:109 | 0.1 | `social.update_competence(..., rate=0.1)` | competence learning rate from reaction outcomes | C | arbitrary skill acquisition rate |
| thermobox/world_social.py:122 | 0.1 | `social.update_competence(..., rate=0.1)` | competence learning rate from seize outcomes | C | arbitrary skill acquisition rate |
| thermobox/world_social.py:148 | 0.1 | `social.update_competence(..., rate=0.1)` | competence learning rate from trade outcomes | C | arbitrary skill acquisition rate |
| thermobox/world_social.py:157 | 0.5 | `trust_in=0.5` | default trust level in prestige calculation | C | arbitrary social trust default |
| thermobox/world_social.py:178 | 0.05 | `sexgen.learn_expression(..., lr=0.05)` | expression style learning rate from teacher | C | arbitrary cultural transmission rate |
| thermobox/world_social.py:234 | 1.0 | `courtship_cost = 1.0 * base_metab` | courtship interaction energy cost | C | arbitrary mating effort cost |
| thermobox/world_social.py:257 | 255.0 | `vig = float(genome_i[G_PERCEPT]) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_social.py:291 | 0.5 | `trust_in=0.5` | candidate prestige trust input | C | arbitrary candidate trust default |
| thermobox/world_social.py:294 | 255.0 | `float(np.mean(...)) / 255.0` | genetic distance genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_social.py:296 | 0.1 | `base_noise=0.1 * info_mult` | health observation perception noise base scale | C | arbitrary perception error scale |
| thermobox/world_social.py:297 | 1.0 | `base_noise=1.0 * info_mult` | energy observation perception noise base scale | C | arbitrary perception error scale |
| thermobox/world_social.py:298 | 0.1 | `base_noise=0.1 * info_mult` | competence observation perception noise base scale | C | arbitrary perception error scale |
| thermobox/world_social.py:299 | 0.1 | `base_noise=0.1 * info_mult` | prestige observation perception noise base scale | C | arbitrary perception error scale |
| thermobox/world_social.py:300 | 0.1 | `base_noise=0.1 * info_mult` | similarity observation perception noise base scale | C | arbitrary perception error scale |
| thermobox/world_social.py:301 | 0.1 | `base_noise=0.1 * info_mult` | deviation observation perception noise base scale | C | arbitrary perception error scale |
| thermobox/world_social.py:308 | 3 | `depth=3` | kinship pedigree search depth | P | genealogical search depth parameter |
| thermobox/world_social.py:324 | 3.0 | `social.choose_mate(..., k=3.0)` | mate choice softmax sharpness temperature | C | arbitrary mate choice selectivity parameter |
| thermobox/world_social.py:333 | 500 | `len(self._recent_mate_pairs) > 500` | mate pair history buffer capacity | P | history buffer capacity parameter |
| thermobox/world_social.py:355 | 0.5 | `parent_expr = 0.5 * (self.expr[mother] + self.expr[father])` | parental expression midpoint inheritance | D | equal biparental transmission |
| thermobox/world_social.py:359 | 0.05 | `noise = rng.normal(0.0, 0.05, size=sexgen.STYLE_DIM)` | expression mutation noise standard deviation on birth | C | arbitrary cultural mutation noise scale |
| thermobox/world_social.py:363 | 0.5 | `self.competence[child, :] = 0.5` | newborn initial competence | C | arbitrary competence baseline |
| thermobox/world_social.py:374 | 0.5 | `extra_cost = 0.5 * child_energy` | maternal asymmetric reproductive energy endowment | C | arbitrary maternal investment premium |

### thermobox/world_disc.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_disc.py:36 | 100 | `self.window: int = int(window)` | discovery metrics sliding window length in ticks | P | metric analysis window parameter |
| thermobox/world_disc.py:40 | 20000 | `self.ledger = DeceptionLedger(capacity=20000)` | deception ledger record capacity | P | buffer capacity parameter |

### thermobox/world_info.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_info.py:86 | 1 | `range=1` | acoustic communication broadcast radius in cells | P | communication range parameter |
| thermobox/world_info.py:89 | 0.02 | `noise=0.02` | acoustic communication transmission noise rate | C | arbitrary channel distortion rate |
| thermobox/world_info.py:91 | 0.01 | `emit_cost=0.01` | acoustic signal emission energy expenditure | C | arbitrary signaling metabolic cost |
| thermobox/world_info.py:92 | 0.002 | `attend_cost=0.002` | acoustic signal reception / listening energy expenditure | C | arbitrary reception metabolic cost |
| thermobox/world_info.py:120 | 5000 | `self.private_ledger = DeceptionLedger(capacity=5000)` | private deception ledger capacity | P | buffer capacity parameter |
| thermobox/world_info.py:158 | 255.0 | `aggr = float(a["genome"][speaker_idx, G_AGGR]) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_info.py:159 | 255.0 | `trust_gene = float(a["genome"][speaker_idx, G_TRUST]) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_info.py:162 | 0.8 | `min(1.0, max(0.8, 0.2 * aggr * (1.0 - trust_gene) * scale))` | boosted lie probability floor | C | arbitrary deception floor |
| thermobox/world_info.py:162 | 0.2 | `0.2 * aggr * (1.0 - trust_gene) * scale` | base deception probability sensitivity | C | arbitrary deception probability slope |
| thermobox/world_info.py:325 | 255.0 | `social_prob = float(a["genome"][i, G_SOCIAL]) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_info.py:326 | 0.45 | `rng.random() < social_prob * 0.45` | spontaneous communication probability scaling | C | arbitrary communication frequency slope |
| thermobox/world_info.py:347 | 0.8 | `rng.random() < 0.8` | face-to-face shared attention partner preference | C | arbitrary co-location interaction bias |
| thermobox/world_info.py:386 | 0.5 | `conf = 0.5` | fallback location belief confidence | C | arbitrary default confidence |
| thermobox/world_info.py:422 | 0.2 | `weight = 0.2 + 0.6 * rel_prestige` | baseline convention imitation weight intercept | C | arbitrary imitation intercept |
| thermobox/world_info.py:422 | 0.6 | `... + 0.6 * rel_prestige` | prestige scaling on convention imitation weight | C | arbitrary social prestige weight slope |
| thermobox/world_info.py:429 | 0.9 | `weight = min(0.9, max(0.1, weight))` | convention imitation weight ceiling | C | arbitrary imitation weight ceiling |
| thermobox/world_info.py:429 | 0.1 | `weight = min(0.9, max(0.1, weight))` | convention imitation weight floor | C | arbitrary imitation weight floor |
| thermobox/world_info.py:441 | 0.5 | `lr_l = 0.5 * (float(a["genome"][l_idx, G_LEARN]) / 255.0 + 0.2)` | listener ostensive learning rate multiplier | C | arbitrary language acquisition rate scale |
| thermobox/world_info.py:441 | 0.2 | `... + 0.2` | listener ostensive learning rate base intercept | C | arbitrary language acquisition rate intercept |
| thermobox/world_info.py:442 | 0.25 | `lr_t = 0.25 * (float(a["genome"][t_idx, G_LEARN]) / 255.0 + 0.1)` | teacher ostensive learning rate multiplier | C | arbitrary language adaptation rate scale |
| thermobox/world_info.py:442 | 0.1 | `... + 0.1` | teacher ostensive learning rate base intercept | C | arbitrary language adaptation rate intercept |
| thermobox/world_info.py:445 | 0.7 | `weight=max(0.7, weight)` | co-located shared attention imitation weight floor | C | arbitrary co-location imitation floor |
| thermobox/world_info.py:453 | 0.7 | `weight=0.7` | location referent imitation weight | C | arbitrary location imitation weight |
| thermobox/world_info.py:457 | 0.6 | `weight=0.6` | random vocabulary imitation weight | C | arbitrary vocabulary imitation weight |
| thermobox/world_info.py:472 | 0.5 | `factor = 0.5 if rng.random() < 0.5 else 1.5` | property lie distortion factor lower value | C | arbitrary deception magnitude |
| thermobox/world_info.py:472 | 1.5 | `factor = 0.5 if rng.random() < 0.5 else 1.5` | property lie distortion factor upper value | C | arbitrary deception magnitude |
| thermobox/world_info.py:497 | 255.0 | `trust = float(a["genome"][j, G_TRUST]) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_info.py:499 | 0.9 | `discounted_conf = conf * trust * (0.9 ** (hops + 1))` | rumour credibility decay factor per hop | C | arbitrary multi-hop hearsay discount |
| thermobox/world_info.py:542 | 0.4 | `lr_listener = 0.4 * (float(a["genome"][j, G_LEARN]) / 255.0 + 0.1)` | listener ostensive reinforcement rate multiplier | C | arbitrary reinforcement learning scale |
| thermobox/world_info.py:542 | 0.1 | `... + 0.1` | listener ostensive reinforcement rate offset | C | arbitrary reinforcement learning offset |
| thermobox/world_info.py:546 | 0.2 | `lr_speaker = 0.2 * (float(a["genome"][i, G_LEARN]) / 255.0 + 0.1)` | speaker ostensive reinforcement rate multiplier | C | arbitrary reinforcement learning scale |
| thermobox/world_info.py:546 | 0.1 | `... + 0.1` | speaker ostensive reinforcement rate offset | C | arbitrary reinforcement learning offset |
| thermobox/world_info.py:550 | 0.5 | `weight=0.5` | post-communication convention alignment weight | C | arbitrary alignment weight |
| thermobox/world_info.py:606 | 50 | `current_tick - lie_tick > 50` | lie listener action tracking window in ticks | P | attribution horizon parameter |
| thermobox/world_info.py:640 | 50 | `target_tick = current_tick - 50` | lie speaker gain evaluation lag in ticks | P | attribution horizon parameter |
| thermobox/world_info.py:658 | 10000 | `len(self._lie_speaker_energy) > 10000` | speaker energy tracking cache size ceiling | P | cache capacity parameter |
| thermobox/world_info.py:659 | 200 | `old_cutoff = current_tick - 200` | speaker energy tracking cache purge age | P | cache retention window parameter |

### thermobox/world_phys.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_phys.py:280 | 0.01 | `return np.maximum(0.01, mult)` | enzyme thermal efficiency floor | C | arbitrary physiological activity floor |
| thermobox/world_phys.py:301 | 2 | `stress = ((t_env - t_opt) / t_width) ** 2` | thermal stress quadratic exponent | D | Gaussian thermal tolerance curve exponent |
| thermobox/world_phys.py:315 | 0.2 | `ins[k] = 0.2` | default carried cargo thermal insulation factor | C | arbitrary insulation baseline |
| thermobox/world_phys.py:317 | 0.2 | `ins[k] = 0.2` | fallback thermal insulation factor | C | arbitrary insulation baseline |
| thermobox/world_phys.py:319 | 0.1 | `mult = 1.0 + 0.1 * stress * (1.0 - 0.5 * ins)` | thermal stress movement cost scaling factor | C | arbitrary locomotion penalty weight |
| thermobox/world_phys.py:319 | 0.5 | `1.0 - 0.5 * ins` | insulation mitigation efficacy factor | C | arbitrary insulation effectiveness |
| thermobox/world_phys.py:320 | 0.1 | `res = np.maximum(0.1, mult)` | movement cost multiplier floor | C | arbitrary move cost floor |
| thermobox/world_phys.py:418 | 0.5 | `min(avail * 0.5, ...)` | maximum fraction of cell mineral stock assimilated per meal | C | arbitrary ingestion assimilation ceiling |
| thermobox/world_phys.py:419 | 2 | `max(0.0, 2 * base_mass - float(np.sum(self.body.body_el[r])))` | maximum body mass growth limit factor | C | arbitrary body mass ceiling |
| thermobox/world_phys.py:438 | 0.1 | `growth_cost = self.sim._pay(int(r), 0.1 * (m_after - m_before))` | metabolic biosynthesis energy cost per unit biomass growth | C | arbitrary assembly metabolic cost |
| thermobox/world_phys.py:469 | -1/3 | `toxic_loads *= np.maximum(body_mass(self.body, alive), 1e-6) ** (-1/3)` | surface-to-volume allometric scaling exponent | D | geometric surface/volume scaling of 3D organism |
| thermobox/world_phys.py:482 | 0.005 | `metabolize(..., k0=0.005, ...)` | basal metabolism rate constant | C | arbitrary basal metabolic rate |
| thermobox/world_phys.py:521 | 1.5 | `repair_avail = np.minimum(self.body.fuel[alive], metabolic_rates * 1.5)` | maximum repair energy allocation ceiling | C | arbitrary biological repair limit |
| thermobox/world_phys.py:552 | 0.2 | `self.body.fuel[r] <= 0.0 and self.body.integrity[r] < 0.2` | structural integrity threshold for fatal starvation collapse | C | arbitrary starvation collapse threshold |
| thermobox/world_phys.py:562 | 0.05 | `d_thermal = 0.05 * (t_dist ** 2)` | thermal mortality attribution weight | C | arbitrary cause attribution weight |
| thermobox/world_phys.py:563 | 0.10 | `d_toxic = 0.10 * toxic_loads[k]` | toxic mortality attribution weight | C | arbitrary cause attribution weight |
| thermobox/world_phys.py:564 | 0.005 | `d_baseline = 0.005 * metabolic_rates[k]` | senescence mortality attribution weight | C | arbitrary cause attribution weight |
| thermobox/world_phys.py:593 | 0.85 | `can_reproduce(..., min_mass_factor=0.85)` | minimum body mass factor required for reproduction | C | arbitrary reproductive mass hurdle |
| thermobox/world_phys.py:595 | 35.0 | `if self.body.fuel[i] < 35.0:` | minimum fuel energy required for reproduction | C | arbitrary reproductive energy hurdle |
| thermobox/world_phys.py:598 | 0.05 | `if self.sim.rng.random() >= 0.05 * fec:` | per-tick reproduction probability scaling factor | C | arbitrary reproductive rate |
| thermobox/world_phys.py:621 | 0.3 | `reproduce_matter(..., endowment_fraction=0.3, ...)` | parental matter endowment fraction transferred to offspring | C | arbitrary parental investment fraction |

### thermobox/world_pool.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_pool.py:60 | 1.0 | `T_AMBIENT = 1.0` | thermodynamic ambient reference temperature | P | reduced unit ambient temperature |
| thermobox/world_pool.py:66 | 8 | `K=8` | matter lump storage slots per cell | P | pool slot capacity parameter |
| thermobox/world_pool.py:66 | 1.6 | `ignition_T=1.6` | minimum cell temperature required for fuel ignition | C | arbitrary combustion ignition threshold |
| thermobox/world_pool.py:66 | 2.0 | `tolerable_T=2.0` | maximum cell temperature before thermal burn damage | C | arbitrary biological thermal tolerance |
| thermobox/world_pool.py:67 | 6.0 | `heat_cap=6.0` | cell thermal heat capacity in reduced units | P | cell thermal heat capacity parameter |
| thermobox/world_pool.py:67 | 0.05 | `cooling_rate=0.05` | heat dissipation rate toward ambient per tick | C | arbitrary cooling rate |
| thermobox/world_pool.py:67 | 0.10 | `diffusion_rate=0.10` | thermal spatial conductivity / diffusion rate | C | arbitrary thermal diffusion rate |
| thermobox/world_pool.py:68 | 0.03 | `exploration=0.03` | random exploratory heating probability | C | arbitrary behavioral exploration rate |
| thermobox/world_pool.py:68 | 3.0 | `heat_cost=3.0` | energy paid to spark / heat a cell | C | arbitrary heating action energy cost |
| thermobox/world_pool.py:68 | 2.0 | `burn_cap=2.0` | maximum reaction extent burned per tick | C | arbitrary combustion rate ceiling |
| thermobox/world_pool.py:69 | 3.0 | `ox_per_tick=3.0` | maximum atmospheric oxidiser availability per cell per tick | C | arbitrary atmospheric replenishment limit |
| thermobox/world_pool.py:124 | 192 | `self.credit_horizon = 192` | lookahead horizon for heating credit assignment in ticks | P | credit horizon parameter |
| thermobox/world_pool.py:205 | 2 | `n = 2 + int(r.random() < 0.5)` | initial seeded lumps count per cell | P | initial mineral diversity parameter |
| thermobox/world_pool.py:218 | 8.0 | `qty = float(8.0 + 24.0 * r.random())` | seeded lump initial quantity base intercept | P | initial matter quantity intercept |
| thermobox/world_pool.py:218 | 24.0 | `... + 24.0 * r.random()` | seeded lump initial quantity variation range | P | initial matter quantity range |
| thermobox/world_pool.py:238 | -0.05 | `self.ox_cid not in rxn.consumes or rxn.dG >= -0.05` | exergonicity hurdle for candidate fire reaction | C | arbitrary combustion thermodynamic hurdle |
| thermobox/world_pool.py:665 | 32 | `target = np.clip(observed_gain / max(0.01, qty), -32, 32)` | learning target clamp range | D | numerical bounding |
| thermobox/world_pool.py:667 | 0.12 | `rate = 0.12 + 0.25 * float(a["genome"][i, 4]) / 255.0` | belief learning rate intercept | C | arbitrary learning rate intercept |
| thermobox/world_pool.py:667 | 0.25 | `... + 0.25 * float(a["genome"][i, 4]) / 255.0` | belief learning rate genetic slope | C | arbitrary learning rate slope |
| thermobox/world_pool.py:668 | 0.5 | `rate *= 0.5 + surprise / (1 + surprise)` | surprise scaling intercept | C | arbitrary surprise scaling |
| thermobox/world_pool.py:669 | 0.8 | `estimate = prior + min(0.8, rate) * (target - prior)` | maximum learning rate ceiling | C | arbitrary learning rate ceiling |
| thermobox/world_pool.py:670 | 0.5 | `attn = 0.5 + 0.5 * float(a["genome"][i, 2]) / 255.0` | attention scaling intercept | C | arbitrary attention scaling |
| thermobox/world_pool.py:672 | 0.8 | `0.8 * attn` | memory confidence write multiplier | C | arbitrary memory confidence scale |
| thermobox/world_pool.py:713 | 0.02 | `Tmeas = float(Ttrue + float(self.sensor_rng.normal(0.0, 0.02)))` | honest sensor temperature measurement noise std dev | C | arbitrary measurement noise magnitude |
| thermobox/world_pool.py:716 | 0.5 | `pdet = 1.0 - float(np.exp(-qty / 0.5))` | sensor matter detection probability quantity scale | C | arbitrary sensory perception sensitivity |
| thermobox/world_pool.py:718 | 0.15 | `self.sensor_rng.lognormal(mean=-0.5 * 0.15 ** 2, sigma=0.15)` | honest sensor quantity measurement noise std dev | C | arbitrary sensory perception noise magnitude |
| thermobox/world_pool.py:906 | 2.0 | `val = (float(b[P_ENERGY_YIELD]) * 2.0 + float(b[P_NUTRITION])) * min(qty, 8.0)` | energy yield utility weight for lump take | C | arbitrary nutritional valuation weight |
| thermobox/world_pool.py:908 | 0.25 | `cost = (0.25 * float(np.log1p(min(qty, 8.0) * float(b[P_DENSITY]))) + 0.4)` | carry load cost scaling factor | C | arbitrary burden penalty weight |
| thermobox/world_pool.py:909 | 0.4 | `... + 0.4` | fixed lump take effort hurdle | C | arbitrary take action hurdle |
| thermobox/world_pool.py:910 | 45 | `if val > cost and float(a["energy"][i]) > 45:` | minimum energy required to take pool lump | C | arbitrary energy reserve threshold |
| thermobox/world_pool.py:920 | 0.25 | `keep = qty * (float(b[P_ENERGY_YIELD]) + 0.25 * float(b[P_NUTRITION]))` | nutrition utility retention weight | C | arbitrary retention preference weight |
| thermobox/world_pool.py:921 | 0.5 | `if keep < 0.5 and a["last_action"][i] in (A_STORE, A_REST):` | threshold to drop carried cargo into pool | C | arbitrary cargo discard threshold |
| thermobox/world_pool.py:932 | 55 | `if float(a["energy"][i]) <= 55 * sim.cfg.base_metab:` | minimum energy required to consider heating | C | arbitrary heating surplus threshold |
| thermobox/world_pool.py:937 | 0.2 | `if float(sim.rng.random()) < 0.2:` | exploratory spark heating probability | C | arbitrary spark probability |
| thermobox/world_pool.py:938 | 40 | `amt = min(self.heat_cost, float(a["energy"][i]) - 40)` | heating energy reserve floor | C | arbitrary heating reserve floor |
| thermobox/world_pool.py:951 | 0.2 | `p = 0.2 / (1.0 + _math.exp(-max(-20.0, min(20.0, bestb - 1.5)))) + 0.005` | heating probability sigmoid scale | C | arbitrary heating probability multiplier |
| thermobox/world_pool.py:951 | 1.5 | `bestb - 1.5` | heating benefit threshold offset | C | arbitrary heating hurdle |
| thermobox/world_pool.py:951 | 0.005 | `... + 0.005` | spontaneous heating probability floor | C | arbitrary spontaneous heating floor |
| thermobox/world_pool.py:1369 | 0.02 | `a["health"][rows] = np.maximum(0.0, a["health"][rows] - 0.02 * excess[hot])` | thermal burn health damage rate per excess degree | C | arbitrary thermal injury rate |
| thermobox/world_pool.py:1433 | 2.0 | `self._learn(i, fuel, gained * 2.0, 1.0)` | witnessed fire outcome reward multiplier | C | arbitrary reinforcement weight |

### thermobox/world_soil.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_soil.py:25 | 12 | `learning_delay=12` | delay in ticks before crediting soil amendment returns | P | learning delay parameter |
| thermobox/world_soil.py:25 | 192 | `credit_horizon=192` | maximum lookahead credit horizon in ticks | P | credit horizon parameter |
| thermobox/world_soil.py:26 | 0.025 | `exploration=.025` | spontaneous soil application exploration probability | C | arbitrary behavioral exploration rate |
| thermobox/world_soil.py:26 | 1.0 | `application_cost=1.0` | base energy cost to apply soil amendment | C | arbitrary application labor cost |
| thermobox/world_soil.py:129 | 255 | `patience = 1 - float(a['genome'][i, G_TIMEPREF]) / 255` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_soil.py:132 | 8 | `discount = np.exp(-wait / (8 + self.credit_horizon * patience))` | soil return patience time-horizon offset | C | arbitrary patience scaling intercept |
| thermobox/world_soil.py:134 | 0.25 | `keep = qty * (float(props[P_ENERGY_YIELD]) + .25 * float(props[P_NUTRITION]))` | nutrition utility retention weight | C | arbitrary nutrition valuation weight |
| thermobox/world_soil.py:136 | 0.1 | `(1 + .1 * richness)` | diminishing returns scaling on cell soil richness | C | arbitrary diminishing returns factor |
| thermobox/world_soil.py:155 | 8. | `min(8., float(place[1]) * confidence)` | baseline harvest memory quantity ceiling | C | arbitrary harvest observation ceiling |
| thermobox/world_soil.py:176 | 32 | `target = np.clip(observed_gain / max(.01, record['qty']), -32, 32)` | learning target clamp range | D | numerical bounding |
| thermobox/world_soil.py:178 | 0.12 | `rate = (.12 + .25 * float(a['genome'][i, G_LEARN]) / 255)` | soil learning rate intercept | C | arbitrary learning rate intercept |
| thermobox/world_soil.py:178 | 0.25 | `... + .25 * float(a['genome'][i, G_LEARN]) / 255` | soil learning rate genetic slope | C | arbitrary learning rate slope |
| thermobox/world_soil.py:179 | 0.5 | `rate *= .5 + surprise / (1 + surprise)` | surprise scaling intercept | C | arbitrary surprise scaling |
| thermobox/world_soil.py:180 | 0.8 | `estimate = prior + min(.8, rate) * (target - prior)` | maximum learning rate ceiling | C | arbitrary learning rate cap |
| thermobox/world_soil.py:181 | 0.5 | `attention = .5 + .5 * float(a['genome'][i, G_MEMCAP]) / 255` | attention scaling intercept | C | arbitrary attention scaling |
| thermobox/world_soil.py:181 | 0.5 | `... + .5 * float(a['genome'][i, G_MEMCAP]) / 255` | attention scaling slope | C | arbitrary attention scaling slope |
| thermobox/world_soil.py:183 | 0.8 | `knowledge.mem_write(..., .8 * attention, ...)` | memory confidence write multiplier | C | arbitrary memory confidence scale |
| thermobox/world_soil.py:195 | -0.005 | `sim.rng.lognormal(-.005, .1)` | lognormal noise mean for harvest observation | D | lognormal mean-correction for sigma=0.1 |
| thermobox/world_soil.py:195 | 0.1 | `sim.rng.lognormal(-.005, .1)` | lognormal noise std dev for harvest observation | C | arbitrary sensory observation noise magnitude |
| thermobox/world_soil.py:197 | 0.8 | `knowledge.mem_write(..., .8, sim.tick, ...)` | harvest observation memory confidence | C | arbitrary memory confidence |
| thermobox/world_soil.py:220 | 64 | `if sim.tick % 64 == 0:` | periodic memory cleanup stride in ticks | P | cleanup period parameter |
| thermobox/world_soil.py:235 | 2. | `min(2., qty)` | maximum soil amendment batch applied per action | C | arbitrary application batch limit |

### thermobox/world_planet.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_planet.py:52 | 1000 | `rng = np.random.default_rng(cfg.seed + 1000)` | PRNG seed offset for planetary terrain | P | seed offset parameter |
| thermobox/world_planet.py:85 | 20.0 | `self.sim.eco.cap[land_mask] += (minerals_flat[land_mask] * 20.0)` | mineral richness boost to cell capacity | C | arbitrary mineral enrichment multiplier |
| thermobox/world_planet.py:184 | 0.5 | `avg_r = 0.5 * float(roughness[yi0, xi0] + roughness[yi1, xi1])` | average roughness across movement step | D | arithmetic mean of endpoint roughness |
| thermobox/world_planet.py:185 | 0.5 | `riv_val = 0.5 * float(river[yi0, xi0] + river[yi1, xi1])` | average river presence across movement step | D | arithmetic mean of endpoint river flags |
| thermobox/world_planet.py:187 | 0.5 | `path_discount = 1.0 / (1.0 + 0.5 * riv_val + 0.3 * cst_val)` | river path movement cost discount weight | C | arbitrary river movement bonus |
| thermobox/world_planet.py:187 | 0.3 | `... + 0.3 * cst_val` | coast path movement cost discount weight | C | arbitrary coastal movement bonus |
| thermobox/world_planet.py:188 | 0.1 | `load_penalty = 1.0 + 0.1 * max(0.0, float(load_arr[i])) * avg_r` | carried load and roughness movement penalty scale | C | arbitrary load friction factor |
| thermobox/world_planet.py:261 | 180 | `getattr(cfg, "width", 0) >= 180` | minimum world width for PlanetLayer activation | P | planetary grid scale threshold |
| thermobox/world_planet.py:261 | 90 | `getattr(cfg, "height", 0) >= 90` | minimum world height for PlanetLayer activation | P | planetary grid scale threshold |

### thermobox/world_tribes.py

| file:line | literal | expression (short) | what it controls | class | why |
|---|---|---|---|---|---|
| thermobox/world_tribes.py:42 | 8 | `K_DEFAULT = 8` | maximum social bonds tracked per agent | P | social network degree cap parameter |
| thermobox/world_tribes.py:43 | 20 | `M_DEFAULT = 20` | community detection period in ticks | P | label propagation period parameter |
| thermobox/world_tribes.py:44 | 0.985 | `DECAY_DEFAULT = 0.985` | social bond strength decay factor per tick | C | arbitrary bond half-life |
| thermobox/world_tribes.py:142 | 0.25 | `self._add_or_update_bond(ra, bid, dw=0.25)` | trade interaction bond strength increment | C | arbitrary trade bonding increment |
| thermobox/world_tribes.py:164 | -1.0 | `self._add_or_update_bond(vic_row, att_id, set_weight=-1.0)` | seizure victim hostile bond override | C | arbitrary conflict penalty |
| thermobox/world_tribes.py:182 | 8 | `if len(members) <= 8:` | co-location clique all-to-all bonding ceiling | P | interaction clique ceiling parameter |
| thermobox/world_tribes.py:189 | 0.03 | `self._add_or_update_bond(i1, id2, dw=0.03)` | co-location passive bond strength increment | C | arbitrary passive bonding rate |
| thermobox/world_tribes.py:194 | 4 | `chosen = self.sim.rng.choice(others, size=min(4, len(others)), replace=False)` | crowded cell random co-location sample size | P | interaction sampling parameter |
| thermobox/world_tribes.py:201 | 0.01 | `decay_mask = np.abs(self.bond_w[alive_idx]) < 0.01` | negligible bond prune threshold | D | numerical threshold |
| thermobox/world_tribes.py:263 | 0.5 | `trust_val = max(0.0, min(1.0, 0.5 + 0.5 * w))` | bond to trust conversion base intercept | D | linear normalization from [-1, 1] to [0, 1] |
| thermobox/world_tribes.py:263 | 0.5 | `... + 0.5 * w` | bond to trust conversion slope | D | linear normalization from [-1, 1] to [0, 1] |
| thermobox/world_tribes.py:264 | 0.1 | `conf = max(0.1, min(0.95, abs(w)))` | trust memory confidence floor | C | arbitrary confidence floor |
| thermobox/world_tribes.py:264 | 0.95 | `min(0.95, abs(w))` | trust memory confidence ceiling | C | arbitrary confidence ceiling |
| thermobox/world_tribes.py:298 | 3.0 | `if self.label[c] == my_label: score += 3.0` | in-group partner preference bonus score | C | arbitrary in-group affinity weight |
| thermobox/world_tribes.py:302 | 4.0 | `score += 4.0 * bw` | positive bond partner preference weight | C | arbitrary personal affinity weight |
| thermobox/world_tribes.py:304 | 2.0 | `score = max(0.01, score + 2.0 * bw)` | hostile bond partner avoidance weight | C | arbitrary hostility avoidance weight |
| thermobox/world_tribes.py:342 | 255.0 | `social = float(a["genome"][i, G_SOCIAL]) / 255.0` | genome byte normalization | P | uint8 genome representation depth |
| thermobox/world_tribes.py:344 | 0.15 | `rng.random() < social * 0.15` | spontaneous communication probability scaling | C | arbitrary communication frequency slope |
| thermobox/world_tribes.py:370 | 0.9 | `conf = float(best_eff) * 0.9` | communication confidence discount | C | arbitrary information transmission discount |
| thermobox/world_tribes.py:383 | 0.15 | `self._add_or_update_bond(sender, int(a["id"][receiver]), dw=0.15)` | communication bond reinforcement increment | C | arbitrary communication bonding weight |
| thermobox/world_tribes.py:405 | 1.0 | `self._add_or_update_bond(child, mother_id, set_weight=1.0)` | mother-child initial bond strength | C | arbitrary maternal bond weight |
| thermobox/world_tribes.py:411 | 0.8 | `self._add_or_update_bond(child, father_id, set_weight=0.8)` | father-child initial bond strength | C | arbitrary paternal bond weight |
| thermobox/world_tribes.py:420 | 0.5 | `self._add_or_update_bond(child, b_id, set_weight=b_w * 0.5)` | inherited maternal bond strength discount factor | C | arbitrary intergenerational bond discount |
| thermobox/world_tribes.py:428 | 0.6 | `self._add_or_update_bond(child, s_id, set_weight=0.6)` | sibling initial bond strength | C | arbitrary sibling bond weight |
| thermobox/world_tribes.py:440 | 4 | `_propagate_labels(..., n_iters: int = 4)` | label propagation iteration count | P | community detection iteration parameter |
| thermobox/world_tribes.py:452 | 0.3 | `votes[self.label[r]] = 0.3` | self-tribe identity loyalty bias weight | C | arbitrary tribal loyalty weight |

### Summary Counts (Part 3)
- **Class C (Conventions to replace):** 193
- **Class D (Derivable from physical/mathematical relations):** 20
- **Class P (World parameters / data representations):** 44
- **Total rows:** 257

### Top 5 C-rows shaping survival/starvation
1. **thermobox/ecology.py:372-373 (`0.8`, `0.16`, `0.002`)**: `capacity = np.maximum(0.1, 0.8 * self.cap[:, self.food_element])` and `growth = 0.16 * p * (1 - p / capacity) + 0.002 * capacity`. Dictates base ecosystem primary production and replenishment rate of edible food; when consumption outpaces this growth cap, patch depletion leads directly to agent starvation crashes.
2. **thermobox/ecology.py:385 (`0.32`)**: `growth = np.minimum(growth, 0.32 * self.sunlight / exergy / (1 + 0.025 * load))`. Hard conversion efficiency ceiling from incoming solar radiation to edible food; caps absolute biospheric carrying capacity regardless of mineral abundance.
3. **thermobox/world_phys.py:482 (`0.005`)**: `metabolize(..., k0=0.005, ...)`. Governs the inescapable baseline metabolic energy and structural mass loss per tick; failure to ingest sufficient food continuously degrades tissue integrity toward fatal limits.
4. **thermobox/world_phys.py:552 (`0.2`)**: `self.body.fuel[r] <= 0.0 and self.body.integrity[r] < 0.2`. Hardcoded structural integrity threshold triggering immediate death by starvation once energy reserves are exhausted.
5. **thermobox/world_pool.py:66 / 1369 (`2.0`, `0.02`)**: `tolerable_T = 2.0` and `a["health"][rows] -= 0.02 * excess[hot]`. Environmental thermal tolerance threshold and burn damage rate; fires from exothermic combustion rapidly burn and kill nearby agents if cell heat exceeds tolerable limits.

