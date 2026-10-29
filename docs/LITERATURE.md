TASK_RESULT {"status": "complete", "required": 1, "successful_families": 1, "attempts": [{"spec": "agy:gemini-3.8-flash-medium", "model": "agy/gemini-3.8-flash-medium", "ok": true, "sec": 104, "tok": "63158/5934", "err": "", "cost_usd": null, "native_session": "a8045d07-7013-4471-bf85-bce715bf0fdf", "cache_read_tokens": 36205, "completed_tools": null, "trace": "C:\\Users\\ninja\\.claude\\skills\\emode\\agy_logs\\20261028-074730_6120_1793170050431506800.jsonl", "usage": {"input_tokens": 63158, "output_tokens": 5934, "total_tokens": 69092, "cached_input_tokens": 36205, "thinking_tokens": 4461, "processed_tokens": 105297, "source": "agy", "raw": {"input_tokens": 63158, "output_tokens": 5934, "total_tokens": 69092, "thinking_tokens": 4461, "cache_read_tokens": 36205, "_input_excludes_cache": true}, "input_semantics": "excludes_cache"}, "usage_raw": {"input_tokens": 63158, "output_tokens": 5934, "total_tokens": 69092, "thinking_tokens": 4461, "cache_read_tokens": 36205, "_input_excludes_cache": true}, "workflow_rounds": null, "workflow_trace": null, "tool_stats": null}]}

== agy:gemini-3.8-flash-medium  [agy/gemini-3.8-flash-medium]  OK  104s  tok=63158/5934  cost=subscription; USD unknown

# Literature Note: Open-Ended Graph Chemistry & Mengerian Barter Dynamics



## 1. Assembly Theory & Open-Endedness in Artificial Chemistry

- **Assembly Index ($a_X$)**: Defined as the minimal number of recursive steps required to construct an object $X$ from basic building blocks, where each intermediate formed along the shortest pathway is added to the pool and can be reused in subsequent steps without re-computation (Sharma et al., 2023, *Nature* 622, 321–328, https://doi.org/10.1038/s41586-023-06600-9; Marshall et al., 2021, *Nat. Commun.* 12, 3033, https://doi.org/10.1038/s41467-021-23258-x).

- **Why Simulations Plateau**: Closed monomer budgets, fixed reaction rules, lack of historical memory, and kinetic trapping exhaust the accessible combinatorial space, driving systems into static equilibrium or low-complexity limit cycles (Banzhaf & Yamamoto, 2015, *Artif. Life* 21(1), 73–104, https://doi.org/10.1162/ARTL_a_00176).

- **Drivers of Open-Ended Evolution (OEE)**:

  1. *Hierarchical Encapsulation / Library Expansion*: Promoting stable, high-assembly subgraphs into new irreducible primitive units (Taylor et al., 2016, *Artif. Life* 22(3), 379–423, https://doi.org/10.1162/ARTL_a_00210).

  2. *Open Non-Equilibrium Chemostat Flux*: Constant low-entropy feedstock influx paired with dilution/waste outflow prevents terminal thermodynamic trapping (Ruiz-Mirazo et al., 2020).

  3. *Spatial/Compartmental Niches*: Spatial lattices insulate rare synthetic pathways from parasitic fast-replicating sinks.



## 2. Menger-Style Emergence of a Medium of Exchange in ABMs

- **Mengerian Concept**: Money emerges spontaneously without top-down decree as boundedly rational traders adopt goods with higher "saleability" (*Absatzfähigkeit* / marketability) as intermediate trade tokens to overcome the double coincidence of wants (Menger, 1892, *Econ. J.* 2(6), 439–455, https://doi.org/10.2307/2956146).

- **ABM Formulations**: Kiyotaki & Wright (1989, *J. Polit. Econ.* 97(4), 927–954, https://doi.org/10.1086/261634); Marimon, McGrattan & Sargent (1990, *J. Econ. Dyn. Control* 14(2), 329–373, https://doi.org/10.1016/0165-1889(90)90025-E); Gintis (2007, *Econ. J.* 117(523), 1280–1309, https://doi.org/10.1111/j.1468-0297.2007.02082.x).

- **Key Emergence Conditions**:

  1. *Bilateral Search Frictions*: Decentralized matching with non-overlapping producer-consumer preferences.

  2. *Asymmetric Holding Costs & Durability*: Goods with lower storage/perishability penalties systematically outcompete bulky commodities as trade intermediaries.

  3. *Reinforcement / Social Learning*: Agents adjust acceptance probabilities based on observed liquidity and trade turnaround time.

  4. *Autocatalytic Network Externality*: Rising acceptance increases liquidity, triggering a self-reinforcing lock-in toward 1–2 universal media of exchange.



## 3. Implementable Recommendations for Barter Sim (Assembly Depth Plateau at 6)

1. **Dynamic Turnover via Degradation of Idle Sinks**:

   - *Action*: Introduce a half-life or metabolic decay on un-traded depth $\ge 5$ molecules, recycling locked monomers back into the common pool.

   - *Impact*: Relieves monomer starvation caused by sterile, hoarding sinks.

2. **Emergence of Standardized Low-Depth Intermediate Motifs (Mengerian Currency)**:

   - *Action*: Lower storage/transaction costs for compact, versatile motifs (depth 2–3) and allow agents to settle transactions via these liquid subgraphs.

   - *Impact*: Agents break barter gridlocks by trading intermediate functional groups rather than waiting for complete complex targets.

3. **Hierarchical Subgraph Compounding (Library Compression)**:

   - *Action*: Re-label recurrent depth 3–4 motifs as new primitive atomic tokens in the graph-rewriting grammar.

   - *Impact*: Telescopes depth-6 plateaus by redefining depth relative to modular blocks. *(Uncertain: Frequent graph canonicalization and isomorphism hashing may introduce substantial runtime overhead).*

4. **Chemostat Dilution & Boundary Influx**:

   - *Action*: Couple trade volume or agent metabolism to an open-boundary monomer inflow and waste-flushing rate.

   - *Impact*: Sustains a continuous non-equilibrium driving force, preventing stagnation in finite-resource networks.

5. **Bilateral Deferred Barter (Credit IOUs)**:

   - *Action*: Allow agents to issue zero-mass transferrable credit tokens redeemable for future synthesized graphs.

   - *Impact*: Decouples trade velocity from instantaneous monomer availability. *(Uncertain: Without strict enforcement or reputation penalties, default contagion can collapse agent exchange networks).*

## Update 2026-10-29: verified neighbours and landscape
The earlier text above was produced by a Gemini worker and is not source-checked. For prior art, closest benchmarks, venues and monetisation signals see `docs/LITERATURE_DEEP_RESEARCH.md` (Gemini Deep Research report, checked by the lead; raw report in `docs/gemini_deep_research_raw.txt`, unverified). Sources opened by the lead: Padgett, Lee, Collier 2003 (https://ideas.repec.org/a/oup/indcch/v12y2003i4p843-877.html); Boyle's ModEco / PMM (https://www.comses.net/codebases/3613/ and https://www.comses.net/codebases/5599/); Flow-Lenia (https://arxiv.org/pdf/2506.08569); MaCE (https://arxiv.org/pdf/2507.12306); Multi-Agent Craftax / Craftax-Coop (https://arxiv.org/pdf/2511.04904); ALIEN (https://github.com/chrxh/alien); EconGym (https://arxiv.org/pdf/2506.12110). Not found despite the report's claim: a WebGPU port of Squirm3 called Primordium.

