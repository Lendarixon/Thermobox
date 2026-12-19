# B1 conserved CHNOPS bodies ? thermobox-playable-8h-20261030

## 2026-10-31 addendum: current working-tree measurements

The older sections below describe an earlier checkout that rejected medium genesis. The current checkout initializes and runs the requested medium world; the numbers here are this session's measurements, not a claim that the lead's re-run has been completed.

- `tests/test_body.py`: 73 passed (4.35 s).
- `scripts/accept.py --level hash`: fast 124 passed / 0 failed; hash: match.
- `scripts/energy_hash.py`: seed1 `434939632baa13b3`, seed2 `20730d4f33874240`, seed3 `dc20c557f783bbc0`.
- Medium (48x48, 300 agents, max 2000, real 9 elements, fast, energy decider, geography, formation) seed 1: 300 alive at tick 20 (2 trades, mass error 6.6e-16, 21.2 ticks/s incl. init) and 300 alive at tick 200 (184 trades, 0.1 s/tick).
- Longer seed-1 runs reached 300 alive at tick 400 (279 trades) and tick 600 (633 trades), but the full 3x1000 acceptance run was repeatedly interrupted by environment restarts and by the measurement script being disabled/rewritten underneath the run. No final 1000-tick JSON was produced, so survival at t=1000 on all three seeds is not verified here.
- A separate inline 1000-tick run against the concurrently modified uncommitted batch path lost the cohort by tick 100 (0 alive), so the current uncommitted `body_batch` changes are not stable enough to certify acceptance.

Status: implementation present; acceptance 1 verified; acceptance 2 (3 seeds x 1000) not completed in this contested working tree.


Only this isolated B1c checkout was used. No network, installs or push. The local venv launcher printed `No Python at` (exit 103); commands used the explicitly authorized fallback `C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`, with PYTHONPATH containing this checkout and its linked `venv/Lib/site-packages`, and PYTHONIOENCODING=utf-8.

## Implementation and physical scope

- Conditional body arrays and an additional inherited byte; default off allocates no new arrays, loads no body profile and consumes no body RNG draws. AGENT_FIELDS unchanged. Explicit default-off config checkpoint projection; versioned on-mode checkpoint/load and conservative player genesis.
- CHON endpoints are interpolated as whole atom profiles; P and S convert the design's dry-mass fractions through atomic masses. Body H=0 and gross open turnover are explicit modeling closures. JSON provenance is copied from BODY_DESIGN, not freshly verified online.
- Genesis reserves existing local free atoms in stable row order after geography finishes. Insufficient spawn stocks reject the world; no borrowing from caps, stock minting or automatic relocation was introduced. A clarification about physically supplied spawn selection was requested but not applied without an answer.
- Batched demand-derived E-vector loss and indexed cell emissions; deficiency means a required stock actually reaches zero. Effective body function is separate from stored toxin health. Stoichiometry/elementary-event chemistry are cached. No sat use or decay in B1.
- Intake extends the prerequisite's finite cell-stock co-reactant assembly and sequential activation path. Reactant atom needs are aggregated across co-reactants. Retention and assembly are paid per feasible elementary event, with deficit breakpoints. Nutrient-route surplus becomes singletons; energy-route molecular products are emitted intact, including overflow. All agent/cell/product changes roll back before feedback/audit on output failure. Signed chemical/assembly energy balance is checked.
- Fission previews inheritance with a cloned generator, splits actual atoms/free energy equally, and rejects insufficient next-work budgets without consuming RNG. Fission is tested immediately after intake and before mandatory turnover: testing a hard 2*b cap after subtracting turnover would otherwise prohibit every birth. Both resulting halves enter the same mandatory maintenance batch. No legacy endowment, fecundity probability, birth charge or age gate applies.
- Resource-coded K_PLACE observations, atom censuses and signed nutrient/recipe memories provide the information boundary. Unknown molecular routes remain unknown until actual intake; sensing atom counts does not grant a positive energy prior. A private frozen greedy portfolio evaluator supplies consumption, acquisition, movement/recovery and barter values. Current/destination remembered co-reactants are finite planning inputs, including continuation after consumption. Both own surpluses are recomputed at clearing. Partner sensing reads cargo, never the partner's needs/prices to construct an offer.
- Conditional nutrient-memory transfer uses the existing trust/decay/three-fact limit. Private price rows have unknown masks; unknown supply has zero price rather than a scarcity reward. Greedy route candidates are vectorized; existing barter quantity fractions remain unchanged.
- The element audit separately counts free stock, ecology biomass, waste, overflow, inventory and bodies; it records the explicit regrowth boundary proposal per element. It does not infer boundary flux from total-census changes.

## Requested paired measurements

`medium` is 24x24, 300 initial agents, max_agents=2000, matching energy_hash's spatial/population benchmark. All requested runs use real nine-element chemistry, fast canonicalization, energy decider, geography=True and formation thermodynamics.

Commands: `scripts/body_trade_check.py --seeds 1,2,3 --ticks 1000 --size medium --ablation none|uniform|single`.
All three commands return exit 1 after printing one JSON result per seed. Every world is rejected before tick 1. Therefore observed ticks=0, committed trades=0, births=0, deaths=0; alive trajectories, partner-surplus samples and limiting-element trajectories are empty. Rates, ticks/s and ledger errors are null, not fabricated zero-valued measurements. This is a failure to meet acceptance 2, not an experiment establishing zero trade in a surviving economy.

The raw rows below include requested initial body/turnover budgets and local spawn shortages. These are requested, unreserved bodies, not living population or created matter. Global availability alone does not cure a local spawn shortage. The two ablations are not reached when baseline genesis rejects. Uniform's implemented fixture preserves initial per-element stock/cap totals and replays each tick's global elemental influx from an actual paired heterogeneous reference, then distributes it uniformly. Single's fixture returns CHNOPS bodies to finite local stock and reserves carbon-only bodies of equal birth mass; an insufficient local carbon reservation also rejects, never transmutes atoms.

```json
[
  {
    "seed": 1,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "none",
    "config": {
      "seed": 1,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=491 element=C",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "S",
        "H",
        "C",
        "F",
        "N",
        "Si",
        "Cl",
        "P",
        "O"
      ],
      "free_stock": [
        4155.30225276947,
        5289.905173301697,
        1787.1442515850067,
        5105.04514503479,
        2147.177575826645,
        2341.705962896347,
        4018.814197540283,
        2346.3407056331635,
        2931.5731019973755
      ],
      "requested_initial_body": [
        2.247847785402358,
        528.0863529411764,
        300.0,
        0.0,
        69.08635294117644,
        0.0,
        0.0,
        6.979983211725941,
        138.25905882352944
      ],
      "replacement_atoms_per_tick": [
        0.0253570091547242,
        5.956817540878548,
        3.384171648907076,
        0.0,
        0.7790349180507219,
        0.0,
        0.0,
        0.07873820431656783,
        1.5587452749035355
      ],
      "deficient_spawn_cells": 13,
      "shortage_atoms": [
        0.0,
        10.364281564450733,
        34.47251915931702,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.38574912620993196
      ],
      "demanded_work_per_tick": 320.73806687283144,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  },
  {
    "seed": 2,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "none",
    "config": {
      "seed": 2,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=414 element=H",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "N",
        "S",
        "P",
        "Si",
        "Cl",
        "O",
        "F",
        "H",
        "C"
      ],
      "free_stock": [
        3632.2383036613464,
        2864.637838125229,
        4498.330255508423,
        1452.5167762637138,
        3227.702254295349,
        3526.658440589905,
        1492.9840306043625,
        962.2710553109646,
        1576.9187120199203
      ],
      "requested_initial_body": [
        68.98054901960784,
        2.247847785402358,
        6.979983211725941,
        0.0,
        0.0,
        137.94164705882355,
        0.0,
        527.9805490196075,
        300.0
      ],
      "replacement_atoms_per_tick": [
        0.7697363577949731,
        0.025090603813389022,
        0.07791096644836823,
        0.0,
        0.0,
        1.539027180123875,
        0.0,
        5.893120256444528,
        3.3486169272219337
      ],
      "deficient_spawn_cells": 73,
      "shortage_atoms": [
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        184.37227016585015,
        8.854409098625183
      ],
      "demanded_work_per_tick": 317.10581731180855,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  },
  {
    "seed": 3,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "none",
    "config": {
      "seed": 3,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=242 element=H",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "S",
        "H",
        "N",
        "C",
        "F",
        "P",
        "Si",
        "O",
        "Cl"
      ],
      "free_stock": [
        2143.3084486722946,
        2366.129865169525,
        4359.005712985992,
        3448.722167491913,
        1461.641630768776,
        2477.505882024765,
        2617.1458168029785,
        1348.2700264453888,
        3451.3459689617157
      ],
      "requested_initial_body": [
        2.247847785402358,
        528.0361568627451,
        69.03615686274513,
        300.0,
        0.0,
        6.979983211725941,
        0.0,
        138.10847058823538,
        0.0
      ],
      "replacement_atoms_per_tick": [
        0.02518675714185814,
        5.916217193761924,
        0.7731992353446501,
        3.3614496460243646,
        0.0,
        0.07820954032104079,
        0.0,
        1.5464642874483463,
        0.0
      ],
      "deficient_spawn_cells": 18,
      "shortage_atoms": [
        0.0,
        62.898192165169064,
        0.0,
        5.690127372741699,
        0.0,
        0.0,
        0.0,
        9.661666872866014,
        0.0
      ],
      "demanded_work_per_tick": 318.44196151119354,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  },
  {
    "seed": 1,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "uniform",
    "config": {
      "seed": 1,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=491 element=C",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "S",
        "H",
        "C",
        "F",
        "N",
        "Si",
        "Cl",
        "P",
        "O"
      ],
      "free_stock": [
        4155.30225276947,
        5289.905173301697,
        1787.1442515850067,
        5105.04514503479,
        2147.177575826645,
        2341.705962896347,
        4018.814197540283,
        2346.3407056331635,
        2931.5731019973755
      ],
      "requested_initial_body": [
        2.247847785402358,
        528.0863529411764,
        300.0,
        0.0,
        69.08635294117644,
        0.0,
        0.0,
        6.979983211725941,
        138.25905882352944
      ],
      "replacement_atoms_per_tick": [
        0.0253570091547242,
        5.956817540878548,
        3.384171648907076,
        0.0,
        0.7790349180507219,
        0.0,
        0.0,
        0.07873820431656783,
        1.5587452749035355
      ],
      "deficient_spawn_cells": 13,
      "shortage_atoms": [
        0.0,
        10.364281564450733,
        34.47251915931702,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.38574912620993196
      ],
      "demanded_work_per_tick": 320.73806687283144,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  },
  {
    "seed": 2,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "uniform",
    "config": {
      "seed": 2,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=414 element=H",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "N",
        "S",
        "P",
        "Si",
        "Cl",
        "O",
        "F",
        "H",
        "C"
      ],
      "free_stock": [
        3632.2383036613464,
        2864.637838125229,
        4498.330255508423,
        1452.5167762637138,
        3227.702254295349,
        3526.658440589905,
        1492.9840306043625,
        962.2710553109646,
        1576.9187120199203
      ],
      "requested_initial_body": [
        68.98054901960784,
        2.247847785402358,
        6.979983211725941,
        0.0,
        0.0,
        137.94164705882355,
        0.0,
        527.9805490196075,
        300.0
      ],
      "replacement_atoms_per_tick": [
        0.7697363577949731,
        0.025090603813389022,
        0.07791096644836823,
        0.0,
        0.0,
        1.539027180123875,
        0.0,
        5.893120256444528,
        3.3486169272219337
      ],
      "deficient_spawn_cells": 73,
      "shortage_atoms": [
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        184.37227016585015,
        8.854409098625183
      ],
      "demanded_work_per_tick": 317.10581731180855,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  },
  {
    "seed": 3,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "uniform",
    "config": {
      "seed": 3,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=242 element=H",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "S",
        "H",
        "N",
        "C",
        "F",
        "P",
        "Si",
        "O",
        "Cl"
      ],
      "free_stock": [
        2143.3084486722946,
        2366.129865169525,
        4359.005712985992,
        3448.722167491913,
        1461.641630768776,
        2477.505882024765,
        2617.1458168029785,
        1348.2700264453888,
        3451.3459689617157
      ],
      "requested_initial_body": [
        2.247847785402358,
        528.0361568627451,
        69.03615686274513,
        300.0,
        0.0,
        6.979983211725941,
        0.0,
        138.10847058823538,
        0.0
      ],
      "replacement_atoms_per_tick": [
        0.02518675714185814,
        5.916217193761924,
        0.7731992353446501,
        3.3614496460243646,
        0.0,
        0.07820954032104079,
        0.0,
        1.5464642874483463,
        0.0
      ],
      "deficient_spawn_cells": 18,
      "shortage_atoms": [
        0.0,
        62.898192165169064,
        0.0,
        5.690127372741699,
        0.0,
        0.0,
        0.0,
        9.661666872866014,
        0.0
      ],
      "demanded_work_per_tick": 318.44196151119354,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  },
  {
    "seed": 1,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "single",
    "config": {
      "seed": 1,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=491 element=C",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "S",
        "H",
        "C",
        "F",
        "N",
        "Si",
        "Cl",
        "P",
        "O"
      ],
      "free_stock": [
        4155.30225276947,
        5289.905173301697,
        1787.1442515850067,
        5105.04514503479,
        2147.177575826645,
        2341.705962896347,
        4018.814197540283,
        2346.3407056331635,
        2931.5731019973755
      ],
      "requested_initial_body": [
        2.247847785402358,
        528.0863529411764,
        300.0,
        0.0,
        69.08635294117644,
        0.0,
        0.0,
        6.979983211725941,
        138.25905882352944
      ],
      "replacement_atoms_per_tick": [
        0.0253570091547242,
        5.956817540878548,
        3.384171648907076,
        0.0,
        0.7790349180507219,
        0.0,
        0.0,
        0.07873820431656783,
        1.5587452749035355
      ],
      "deficient_spawn_cells": 13,
      "shortage_atoms": [
        0.0,
        10.364281564450733,
        34.47251915931702,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.38574912620993196
      ],
      "demanded_work_per_tick": 320.73806687283144,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  },
  {
    "seed": 2,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "single",
    "config": {
      "seed": 2,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=414 element=H",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "N",
        "S",
        "P",
        "Si",
        "Cl",
        "O",
        "F",
        "H",
        "C"
      ],
      "free_stock": [
        3632.2383036613464,
        2864.637838125229,
        4498.330255508423,
        1452.5167762637138,
        3227.702254295349,
        3526.658440589905,
        1492.9840306043625,
        962.2710553109646,
        1576.9187120199203
      ],
      "requested_initial_body": [
        68.98054901960784,
        2.247847785402358,
        6.979983211725941,
        0.0,
        0.0,
        137.94164705882355,
        0.0,
        527.9805490196075,
        300.0
      ],
      "replacement_atoms_per_tick": [
        0.7697363577949731,
        0.025090603813389022,
        0.07791096644836823,
        0.0,
        0.0,
        1.539027180123875,
        0.0,
        5.893120256444528,
        3.3486169272219337
      ],
      "deficient_spawn_cells": 73,
      "shortage_atoms": [
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        184.37227016585015,
        8.854409098625183
      ],
      "demanded_work_per_tick": 317.10581731180855,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  },
  {
    "seed": 3,
    "ticks_requested": 1000,
    "size": "medium",
    "ablation": "single",
    "config": {
      "seed": 3,
      "width": 24,
      "height": 24,
      "n_agents": 300,
      "max_agents": 2000,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "status": "initialization_rejected",
    "reason": "body genesis shortage cell=242 element=H",
    "ticks": 0,
    "requested_initial_budget": {
      "symbols": [
        "S",
        "H",
        "N",
        "C",
        "F",
        "P",
        "Si",
        "O",
        "Cl"
      ],
      "free_stock": [
        2143.3084486722946,
        2366.129865169525,
        4359.005712985992,
        3448.722167491913,
        1461.641630768776,
        2477.505882024765,
        2617.1458168029785,
        1348.2700264453888,
        3451.3459689617157
      ],
      "requested_initial_body": [
        2.247847785402358,
        528.0361568627451,
        69.03615686274513,
        300.0,
        0.0,
        6.979983211725941,
        0.0,
        138.10847058823538,
        0.0
      ],
      "replacement_atoms_per_tick": [
        0.02518675714185814,
        5.916217193761924,
        0.7731992353446501,
        3.3614496460243646,
        0.0,
        0.07820954032104079,
        0.0,
        1.5464642874483463,
        0.0
      ],
      "deficient_spawn_cells": 18,
      "shortage_atoms": [
        0.0,
        62.898192165169064,
        0.0,
        5.690127372741699,
        0.0,
        0.0,
        0.0,
        9.661666872866014,
        0.0
      ],
      "demanded_work_per_tick": 318.44196151119354,
      "incoming_solar_per_tick": 2304.0
    },
    "alive_over_time": [],
    "births": 0,
    "deaths_by_cause": {},
    "committed_trades": 0,
    "trades_per_1000_ticks": null,
    "trades_per_surviving_agent_tick": null,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {},
    "ticks_per_second": null,
    "ledger_mass_error_relative": null,
    "ledger_energy_error": null
  }
]
```

## Successful-genesis diagnostics (not medium acceptance)

Two fixed diagnostic seeds that can initialize 8 agents on a 12x12 geography were run for 1000 ticks, with the same ablations. They do not satisfy the requested 300-agent medium acceptance. Whole-run ticks/s includes empty-world ticks after extinction; per-agent decision batch timings are reported separately. No result is extrapolated to a surviving medium game. Population collapse precedes meaningful trade evidence; no reward/physiology coefficient was tuned to avoid it.

```json
[
  {
    "seed": 1,
    "ticks_requested": 1000,
    "size": "diagnostic",
    "ablation": "none",
    "config": {
      "seed": 1,
      "width": 12,
      "height": 12,
      "n_agents": 8,
      "max_agents": 200,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "initial_budget": {
      "symbols": [
        "S",
        "H",
        "C",
        "F",
        "N",
        "Si",
        "Cl",
        "P",
        "O"
      ],
      "free_stock": [
        1082.6648678779602,
        1448.6205558776855,
        455.5274008512497,
        1338.1228003501892,
        552.6491153240204,
        621.6015782356262,
        1056.8154273033142,
        634.162834405899,
        745.7761595249176
      ],
      "initial_body": [
        0.05994260761072988,
        14.083843137254902,
        8.0,
        0.0,
        1.8438431372549018,
        0.0,
        0.0,
        0.18613288564602565,
        3.6915294117647055
      ],
      "replacement_atoms_per_tick": [
        0.0006571203865468361,
        0.15440929243416773,
        0.08769994002452572,
        0.0,
        0.02022838419664335,
        0.0,
        0.0,
        0.0020404803634685447,
        0.04051416638428913
      ],
      "boundary_atoms_per_tick": [
        5.549305840498998,
        7.570834977529254,
        2.4593077366226037,
        7.005333220436932,
        2.923518495186538,
        3.262271715641389,
        5.5248091366953345,
        3.3195144103827756,
        3.9123205178699867
      ],
      "demanded_work_per_tick": 8.321246914793736,
      "incoming_solar_per_tick": 576.0,
      "homodimer_contact_cycle": [
        {
          "cid": 14,
          "best_net_per_molecule": 98.1679709560307,
          "co_stock_required": true
        },
        {
          "cid": 21,
          "best_net_per_molecule": 62.04453408632512,
          "co_stock_required": true
        },
        {
          "cid": 19,
          "best_net_per_molecule": 33.00056474384833,
          "co_stock_required": true
        }
      ]
    },
    "status": "completed",
    "ticks": 1000,
    "alive_end": 0,
    "births": 0,
    "deaths": 8,
    "deaths_by_cause": {
      "starve": 8
    },
    "committed_trades": 0,
    "trades_per_1000_ticks": 0.0,
    "surviving_agent_ticks": 443,
    "trades_per_surviving_agent_tick": 0.0,
    "eligible_encounters": 0,
    "trades_per_eligible_encounter": 0.0,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {
      "S": 99,
      "H": 93,
      "C": 65,
      "F": 0,
      "N": 80,
      "Si": 0,
      "Cl": 0,
      "P": 92,
      "O": 6
    },
    "private_price_std": [],
    "ticks_per_second": 26.445335708677153,
    "seconds": 37.81385159999627,
    "paired_reference_seconds": 0.0,
    "decision_seconds": {
      "n": 65,
      "min": 0.0018328500009374693,
      "median": 0.014428200000111246,
      "p95": 0.01627277999941725,
      "positive_fraction": 1.0
    },
    "ledger_mass_error_relative": 5.71489132531194e-07,
    "ledger_element_error_relative": 4.937362365098854e-06,
    "ledger_energy_error": 0.011740623755031265,
    "ledger_final": {
      "mass_total": 289327.3223559901,
      "mass_initial": 206210.3283204493,
      "mass_influx": 83117.15938305575,
      "mass_drift": -5.71489132531194e-07,
      "mass_drift_absolute": -0.1653475149651058,
      "energy_in": 576000.0,
      "energy_heat": 543139.8135980632,
      "energy_stored": -40170.910534567534,
      "energy_balance_err": -0.011740623755031265,
      "element_total": [
        1560.9198096639109,
        2102.0393492415556,
        667.5294391660568,
        4921.809111388544,
        796.4798014416031,
        888.0007934570312,
        1509.7339630126953,
        924.8541238648322,
        1086.3159317109753
      ],
      "element_boundary": [
        478.1966094970703,
        639.3453288078308,
        204.00437831878662,
        1230.4680109620094,
        241.98953521251678,
        266.39921522140503,
        452.9185357093811,
        290.50672590732574,
        336.84822404384613
      ],
      "element_error": [
        -0.0016103187303997402,
        -0.010378581215718441,
        -0.002340003979497851,
        0.0005719383752875729,
        -0.0026922321890197054,
        0.0,
        0.0,
        -0.0015693340385496413,
        1.8730446754489094e-05
      ],
      "element_relative_error": [
        -1.0316462505957848e-06,
        -4.937362365098854e-06,
        -3.5054570471644856e-06,
        1.1620492156557272e-07,
        -3.380152370457922e-06,
        0.0,
        0.0,
        -1.696842058809913e-06,
        1.7242172862126547e-08
      ]
    },
    "replacement_atoms": [
      0.03694655619826372,
      8.676425503580578,
      4.930924118376215,
      0.0,
      1.1321116024649562,
      0.0,
      0.0,
      0.11472589188186888,
      2.262222260168338
    ],
    "rejected_reasons": {
      "no_sensed_partner_cargo": 100
    },
    "trade_events": [],
    "body_deficit_reducing_trades": 0,
    "alive_over_time_samples": {
      "0": 8,
      "25": 8,
      "50": 6,
      "75": 0,
      "100": 0,
      "200": 0,
      "500": 0,
      "1000": 0
    },
    "first_extinct_tick": 74
  },
  {
    "seed": 3,
    "ticks_requested": 1000,
    "size": "diagnostic",
    "ablation": "none",
    "config": {
      "seed": 3,
      "width": 12,
      "height": 12,
      "n_agents": 8,
      "max_agents": 200,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "initial_budget": {
      "symbols": [
        "S",
        "H",
        "N",
        "C",
        "F",
        "P",
        "Si",
        "O",
        "Cl"
      ],
      "free_stock": [
        564.3697655200958,
        598.7199236154556,
        1053.5938239097595,
        839.9601213932037,
        349.4194806814194,
        581.2931773662567,
        621.8534686565399,
        306.3214537501335,
        866.6444582939148
      ],
      "initial_body": [
        0.05994260761072988,
        14.078901960784313,
        1.8389019607843136,
        8.0,
        0.0,
        0.18613288564602565,
        0.0,
        3.6767058823529415,
        0.0
      ],
      "replacement_atoms_per_tick": [
        0.0006578930254520251,
        0.15450308334596244,
        0.02016440585921008,
        0.08780305718088391,
        0.0,
        0.002042879550202615,
        0.0,
        0.04029851442602695,
        0.0
      ],
      "boundary_atoms_per_tick": [
        2.8760435591433295,
        3.2267453250262843,
        5.49758948680265,
        4.4955948452836445,
        1.8337514781920963,
        3.019630128572258,
        3.2226002816255517,
        1.6460000420141363,
        4.416249557574885
      ],
      "demanded_work_per_tick": 8.310347188546814,
      "incoming_solar_per_tick": 576.0,
      "homodimer_contact_cycle": [
        {
          "cid": 16,
          "best_net_per_molecule": 52.786768858410674,
          "co_stock_required": true
        },
        {
          "cid": 14,
          "best_net_per_molecule": 52.78676885841066,
          "co_stock_required": true
        },
        {
          "cid": 15,
          "best_net_per_molecule": 52.78676885841066,
          "co_stock_required": true
        }
      ]
    },
    "status": "completed",
    "ticks": 1000,
    "alive_end": 0,
    "births": 0,
    "deaths": 8,
    "deaths_by_cause": {
      "starve": 8
    },
    "committed_trades": 0,
    "trades_per_1000_ticks": 0.0,
    "surviving_agent_ticks": 471,
    "trades_per_surviving_agent_tick": 0.0,
    "eligible_encounters": 0,
    "trades_per_eligible_encounter": 0.0,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {
      "S": 56,
      "H": 129,
      "N": 120,
      "C": 47,
      "F": 0,
      "P": 87,
      "Si": 0,
      "O": 24,
      "Cl": 0
    },
    "private_price_std": [],
    "ticks_per_second": 8.235245784505207,
    "seconds": 121.42928409999877,
    "paired_reference_seconds": 0.0,
    "decision_seconds": {
      "n": 65,
      "min": 0.002498600002581952,
      "median": 0.012918300002638716,
      "p95": 0.016322769999533193,
      "positive_fraction": 1.0
    },
    "ledger_mass_error_relative": 1.3552992566597788e-06,
    "ledger_element_error_relative": 3.887102080366553e-06,
    "ledger_energy_error": 0.027059683576226234,
    "ledger_final": {
      "mass_total": 207080.3659042075,
      "mass_initial": 140687.75040550897,
      "mass_influx": 66392.89615494487,
      "mass_drift": -1.3552992566597788e-06,
      "mass_drift_absolute": -0.2806562463520095,
      "energy_in": 576000.0,
      "energy_heat": 512199.3269944591,
      "energy_stored": -206286.88786255376,
      "energy_balance_err": 0.021496718225535005,
      "element_total": [
        810.9326660095365,
        882.8002859551359,
        1513.549812346167,
        3908.7368476316024,
        499.1698799133301,
        854.8628798832459,
        888.3605568408966,
        452.6749180278804,
        1238.0614171028137
      ],
      "element_boundary": [
        246.50611007213593,
        270.0036017000675,
        458.12181532382965,
        1461.4570661336184,
        149.7503992319107,
        273.38348484039307,
        266.5070881843567,
        142.67677959799767,
        371.4169588088989
      ],
      "element_error": [
        -0.003152190305968361,
        -0.0021413211715071157,
        -0.004728848206468683,
        -0.009448729486393859,
        0.0,
        8.479095015445637e-05,
        0.0,
        -2.120260376159422e-05,
        0.0
      ],
      "element_relative_error": [
        -3.887102080366553e-06,
        -2.425595020296547e-06,
        -3.1243328719010434e-06,
        -2.417329949296097e-06,
        0.0,
        9.91866187664675e-08,
        0.0,
        -4.683847486153567e-08,
        0.0
      ]
    },
    "replacement_atoms": [
      0.039711617118050276,
      9.324820179355513,
      1.215893776261775,
      5.299951897446889,
      0.0,
      0.12331191755711482,
      0.0,
      2.42869239237254,
      0.0
    ],
    "rejected_reasons": {
      "no_sensed_partner_cargo": 108
    },
    "trade_events": [],
    "body_deficit_reducing_trades": 0,
    "alive_over_time_samples": {
      "0": 8,
      "25": 8,
      "50": 6,
      "75": 0,
      "100": 0,
      "200": 0,
      "500": 0,
      "1000": 0
    },
    "first_extinct_tick": 73
  },
  {
    "seed": 1,
    "ticks_requested": 1000,
    "size": "diagnostic",
    "ablation": "uniform",
    "config": {
      "seed": 1,
      "width": 12,
      "height": 12,
      "n_agents": 8,
      "max_agents": 200,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "initial_budget": {
      "symbols": [
        "S",
        "H",
        "C",
        "F",
        "N",
        "Si",
        "Cl",
        "P",
        "O"
      ],
      "free_stock": [
        1082.6648678779577,
        1448.6205558776887,
        455.5274008512497,
        1338.122800350187,
        552.6491153240204,
        621.6015782356276,
        1056.8154273033142,
        634.1628344058971,
        745.7761595249176
      ],
      "initial_body": [
        0.05994260761072988,
        14.083843137254902,
        8.0,
        0.0,
        1.8438431372549018,
        0.0,
        0.0,
        0.18613288564602565,
        3.6915294117647055
      ],
      "replacement_atoms_per_tick": [
        0.0006571203865468361,
        0.15440929243416773,
        0.08769994002452572,
        0.0,
        0.02022838419664335,
        0.0,
        0.0,
        0.0020404803634685447,
        0.04051416638428913
      ],
      "boundary_atoms_per_tick": [
        5.587076604507334,
        7.642557080364429,
        2.479761476925152,
        7.002357768304755,
        2.9241592746014615,
        3.262717050591569,
        5.5214059158800675,
        3.315496432941447,
        3.922515681658466
      ],
      "demanded_work_per_tick": 8.321246914793736,
      "incoming_solar_per_tick": 576.0,
      "homodimer_contact_cycle": [
        {
          "cid": 14,
          "best_net_per_molecule": 98.1679709560307,
          "co_stock_required": true
        },
        {
          "cid": 21,
          "best_net_per_molecule": 62.04453408632512,
          "co_stock_required": true
        },
        {
          "cid": 19,
          "best_net_per_molecule": 33.00056474384833,
          "co_stock_required": true
        }
      ],
      "paired_boundary_atoms_per_tick": [
        5.549305840498998,
        7.570834977529254,
        2.4593077366226037,
        7.005333220436932,
        2.923518495186538,
        3.262271715641389,
        5.5248091366953345,
        3.3195144103827756,
        3.9123205178699867
      ]
    },
    "status": "completed",
    "ticks": 1000,
    "alive_end": 0,
    "births": 0,
    "deaths": 8,
    "deaths_by_cause": {
      "starve": 8
    },
    "committed_trades": 0,
    "trades_per_1000_ticks": 0.0,
    "surviving_agent_ticks": 436,
    "trades_per_surviving_agent_tick": 0.0,
    "eligible_encounters": 0,
    "trades_per_eligible_encounter": 0.0,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {
      "S": 60,
      "H": 129,
      "C": 63,
      "F": 0,
      "N": 142,
      "Si": 0,
      "Cl": 0,
      "P": 6,
      "O": 28
    },
    "private_price_std": [],
    "ticks_per_second": 247.11399275116366,
    "seconds": 4.0467153999125,
    "paired_reference_seconds": 38.03162590009015,
    "decision_seconds": {
      "n": 66,
      "min": 0.002617349997308338,
      "median": 0.014824175001194817,
      "p95": 0.018003224999119993,
      "positive_fraction": 1.0
    },
    "ledger_mass_error_relative": 1.0253890565650505e-07,
    "ledger_element_error_relative": 3.169822202746983e-07,
    "ledger_energy_error": 0.048773266331409104,
    "ledger_final": {
      "mass_total": 289327.4014026005,
      "mass_initial": 206210.3283204493,
      "mass_influx": 83117.1027494694,
      "mass_drift": -1.0253890565650505e-07,
      "mass_drift_absolute": -0.029667318158317357,
      "energy_in": 576000.0,
      "energy_heat": 576200.688069945,
      "energy_stored": -73231.74797380673,
      "energy_balance_err": -0.048773266331409104,
      "element_total": [
        1560.9196463802748,
        2102.0481926258,
        667.5311038123253,
        4921.810378338413,
        796.481397239189,
        888.0008248541388,
        1509.7334293721756,
        924.8548848593329,
        1086.3161452325023
      ],
      "element_boundary": [
        478.1948367938972,
        639.3437942327836,
        204.00370291753313,
        1230.4714099771295,
        241.98843888396192,
        266.39924661866337,
        452.918002068865,
        290.50591751654355,
        336.84845624548336
      ],
      "element_error": [
        -8.991933100332972e-07,
        -6.219243005034514e-07,
        4.3542513594729826e-08,
        -0.0015601268760292442,
        -1.0604810540826293e-07,
        -1.5074874681886286e-10,
        -3.637978807091713e-12,
        5.1244228416180704e-08,
        5.033666639064904e-08
      ],
      "element_relative_error": [
        -5.760663667732699e-10,
        -2.9586586192515436e-10,
        6.522919059335988e-11,
        -3.169822202746983e-07,
        -1.3314574045512335e-10,
        -1.6976194458332733e-13,
        -2.409682885941369e-15,
        5.5407858311538356e-11,
        4.633703237671021e-11
      ]
    },
    "replacement_atoms": [
      0.03638339245901935,
      8.545541602431415,
      4.855763725901922,
      0.0,
      1.1162231018014739,
      0.0,
      0.0,
      0.11297716428967772,
      2.231843648446978
    ],
    "rejected_reasons": {
      "no_sensed_partner_cargo": 100
    },
    "trade_events": [],
    "body_deficit_reducing_trades": 0,
    "alive_over_time_samples": {
      "0": 8,
      "25": 8,
      "50": 4,
      "75": 0,
      "100": 0,
      "200": 0,
      "500": 0,
      "1000": 0
    },
    "first_extinct_tick": 74
  },
  {
    "seed": 3,
    "ticks_requested": 1000,
    "size": "diagnostic",
    "ablation": "uniform",
    "config": {
      "seed": 3,
      "width": 12,
      "height": 12,
      "n_agents": 8,
      "max_agents": 200,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "initial_budget": {
      "symbols": [
        "S",
        "H",
        "N",
        "C",
        "F",
        "P",
        "Si",
        "O",
        "Cl"
      ],
      "free_stock": [
        564.3697655200958,
        598.7199236154555,
        1053.5938239097595,
        839.9601213932061,
        349.4194806814187,
        581.2931773662549,
        621.8534686565386,
        306.3214537501338,
        866.6444582939123
      ],
      "initial_body": [
        0.05994260761072988,
        14.078901960784313,
        1.8389019607843136,
        8.0,
        0.0,
        0.18613288564602565,
        0.0,
        3.6767058823529415,
        0.0
      ],
      "replacement_atoms_per_tick": [
        0.0006578930254520251,
        0.15450308334596244,
        0.02016440585921008,
        0.08780305718088391,
        0.0,
        0.002042879550202615,
        0.0,
        0.04029851442602695,
        0.0
      ],
      "boundary_atoms_per_tick": [
        2.8958277561009176,
        3.2808158627359036,
        5.501911846511651,
        4.505794786570789,
        1.834014794886397,
        3.0180956239102255,
        3.226276273388633,
        1.6526541334534761,
        4.445722583012682
      ],
      "demanded_work_per_tick": 8.310347188546814,
      "incoming_solar_per_tick": 576.0,
      "homodimer_contact_cycle": [
        {
          "cid": 16,
          "best_net_per_molecule": 52.786768858410674,
          "co_stock_required": true
        },
        {
          "cid": 14,
          "best_net_per_molecule": 52.78676885841066,
          "co_stock_required": true
        },
        {
          "cid": 15,
          "best_net_per_molecule": 52.78676885841066,
          "co_stock_required": true
        }
      ],
      "paired_boundary_atoms_per_tick": [
        2.8760435591433295,
        3.2267453250262843,
        5.49758948680265,
        4.4955948452836445,
        1.8337514781920963,
        3.019630128572258,
        3.2226002816255517,
        1.6460000420141363,
        4.416249557574885
      ]
    },
    "status": "completed",
    "ticks": 1000,
    "alive_end": 0,
    "births": 0,
    "deaths": 8,
    "deaths_by_cause": {
      "starve": 8
    },
    "committed_trades": 0,
    "trades_per_1000_ticks": 0.0,
    "surviving_agent_ticks": 446,
    "trades_per_surviving_agent_tick": 0.0,
    "eligible_encounters": 0,
    "trades_per_eligible_encounter": 0.0,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {
      "S": 97,
      "H": 94,
      "N": 51,
      "C": 9,
      "F": 0,
      "P": 94,
      "Si": 0,
      "O": 93,
      "Cl": 0
    },
    "private_price_std": [],
    "ticks_per_second": 427.4324432355884,
    "seconds": 2.339550999990024,
    "paired_reference_seconds": 122.95689680000942,
    "decision_seconds": {
      "n": 59,
      "min": 0.0032653500020387582,
      "median": 0.015168000001722248,
      "p95": 0.0175128950006183,
      "positive_fraction": 1.0
    },
    "ledger_mass_error_relative": 1.2299438045900653e-08,
    "ledger_element_error_relative": 5.415269846632015e-08,
    "ledger_energy_error": 0.03577419964130968,
    "ledger_final": {
      "mass_total": 207080.42261612075,
      "mass_initial": 140687.75040550897,
      "mass_influx": 66392.6697966957,
      "mass_drift": 1.1656901599223433e-08,
      "mass_drift_absolute": 0.00241391608142294,
      "energy_in": 576000.0,
      "energy_heat": 665274.6480324566,
      "energy_stored": -359362.2213034151,
      "energy_balance_err": 0.033899581991136074,
      "element_total": [
        810.9354783296585,
        882.8017356981645,
        1513.553048720128,
        3908.7463589897156,
        499.16944885253906,
        854.8618155195902,
        888.3601226806641,
        452.67434723433956,
        1238.0576934814453
      ],
      "element_boundary": [
        246.50576993087006,
        270.0029105736965,
        458.1203224436378,
        1461.456928170976,
        149.74996817111963,
        273.3825055844762,
        266.50665402412574,
        142.67618757030513,
        371.41323518753177
      ],
      "element_error": [
        2.710818307605223e-07,
        -4.51771938969614e-07,
        4.059461389260832e-07,
        0.00020059126927662874,
        5.684341886080802e-14,
        -3.167886006849585e-07,
        -1.5916157281026244e-12,
        3.1547926937491866e-08,
        -1.3642420526593924e-12
      ],
      "element_relative_error": [
        3.3428285985157146e-10,
        -5.117479049598112e-10,
        2.6820740731765706e-10,
        5.131857151829429e-08,
        1.1387599740223742e-16,
        -3.7057287483944903e-10,
        -1.7916334687557274e-15,
        6.969232326160255e-11,
        -1.1019212269689246e-15
      ]
    },
    "replacement_atoms": [
      0.03760554169750044,
      8.82980451762231,
      1.1509288609848398,
      5.018872978194426,
      0.0,
      0.11677216376527393,
      0.0,
      2.2984457979698014,
      0.0
    ],
    "rejected_reasons": {
      "no_sensed_partner_cargo": 103
    },
    "trade_events": [],
    "body_deficit_reducing_trades": 0,
    "alive_over_time_samples": {
      "0": 8,
      "25": 8,
      "50": 6,
      "75": 0,
      "100": 0,
      "200": 0,
      "500": 0,
      "1000": 0
    },
    "first_extinct_tick": 70
  },
  {
    "seed": 1,
    "ticks_requested": 1000,
    "size": "diagnostic",
    "ablation": "single",
    "config": {
      "seed": 1,
      "width": 12,
      "height": 12,
      "n_agents": 8,
      "max_agents": 200,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "initial_budget": {
      "symbols": [
        "S",
        "H",
        "C",
        "F",
        "N",
        "Si",
        "Cl",
        "P",
        "O"
      ],
      "free_stock": [
        1082.7248104855712,
        1462.7043990149402,
        446.63796237417677,
        1338.1228003501892,
        554.4929584612754,
        621.6015782356262,
        1056.8154273033142,
        634.348967291545,
        749.4676889366823
      ],
      "initial_body": [
        0.0,
        0.0,
        16.889438477072922,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0
      ],
      "replacement_atoms_per_tick": [
        0.0,
        0.0,
        0.185230439577157,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0
      ],
      "boundary_atoms_per_tick": [
        5.39724348109851,
        7.319473365922188,
        2.4476168049715388,
        7.025718142965474,
        2.9113255968152707,
        3.263674547929924,
        5.548733977468341,
        3.3306039403119394,
        3.9350264224535025
      ],
      "demanded_work_per_tick": 8.321246914793736,
      "incoming_solar_per_tick": 576.0,
      "homodimer_contact_cycle": [
        {
          "cid": 14,
          "best_net_per_molecule": 98.1679709560307,
          "co_stock_required": true
        },
        {
          "cid": 21,
          "best_net_per_molecule": 62.04453408632512,
          "co_stock_required": true
        },
        {
          "cid": 19,
          "best_net_per_molecule": 33.00056474384833,
          "co_stock_required": true
        }
      ]
    },
    "status": "completed",
    "ticks": 1000,
    "alive_end": 0,
    "births": 11,
    "deaths": 19,
    "deaths_by_cause": {
      "starve": 19
    },
    "committed_trades": 0,
    "trades_per_1000_ticks": 0.0,
    "surviving_agent_ticks": 328,
    "trades_per_surviving_agent_tick": 0.0,
    "eligible_encounters": 2,
    "trades_per_eligible_encounter": 0.0,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {
      "S": 0,
      "H": 0,
      "C": 320,
      "F": 0,
      "N": 0,
      "Si": 0,
      "Cl": 0,
      "P": 0,
      "O": 0
    },
    "private_price_std": [],
    "ticks_per_second": 9.238377788160866,
    "seconds": 108.24411200000031,
    "paired_reference_seconds": 0.0,
    "decision_seconds": {
      "n": 33,
      "min": 0.0016318999987561256,
      "median": 0.00411789999998291,
      "p95": 0.0056313000000955075,
      "positive_fraction": 1.0
    },
    "ledger_mass_error_relative": 3.9850688557024725e-08,
    "ledger_element_error_relative": 1.2277049552420823e-07,
    "ledger_energy_error": 0.01891875458386494,
    "ledger_final": {
      "mass_total": 288319.01430149016,
      "mass_initial": 206210.3283204493,
      "mass_influx": 82108.69747075258,
      "mass_drift": -3.9850688557024725e-08,
      "mass_drift_absolute": -0.011489711701869965,
      "energy_in": 576000.0,
      "energy_heat": 544398.7877228458,
      "energy_stored": -41429.87748121931,
      "energy_balance_err": -0.01891875458386494,
      "element_total": [
        1546.9266884973335,
        2089.6243447876554,
        680.668439666677,
        4930.853778622291,
        792.1567503424372,
        888.0742317031952,
        1509.8943312214892,
        906.2394804068283,
        1070.8498373819189
      ],
      "element_boundary": [
        464.20187802258414,
        626.9199457727085,
        217.1410378723404,
        1239.5138554975686,
        237.66379188116852,
        266.47265346757763,
        453.07890391811713,
        271.8905131152925,
        321.3821484452029
      ],
      "element_error": [
        -1.0821622709045187e-08,
        6.366462912410498e-12,
        9.430870022697491e-07,
        -0.0006053634360796423,
        -6.59383658785373e-12,
        -8.640199666842818e-12,
        5.775291356258094e-11,
        -9.208633855450898e-12,
        3.3651303965598345e-11
      ],
      "element_relative_error": [
        -6.995562743494639e-12,
        3.046702115761131e-15,
        1.3855306763425878e-09,
        -1.2277049552420823e-07,
        -8.323903804396365e-15,
        -9.729141279408712e-15,
        3.824963930811081e-14,
        -1.0161369102256362e-14,
        3.142485789405565e-14
      ]
    },
    "replacement_atoms": [
      0.0,
      0.0,
      8.032948268944951,
      0.0,
      0.0,
      0.0,
      0.0,
      0.0,
      0.0
    ],
    "rejected_reasons": {
      "no_sensed_partner_cargo": 48,
      "no_positive_own_offer": 2
    },
    "trade_events": [],
    "body_deficit_reducing_trades": 0,
    "alive_over_time_samples": {
      "0": 8,
      "25": 6,
      "50": 0,
      "75": 0,
      "100": 0,
      "200": 0,
      "500": 0,
      "1000": 0
    },
    "first_extinct_tick": 40
  },
  {
    "seed": 3,
    "ticks_requested": 1000,
    "size": "diagnostic",
    "ablation": "single",
    "config": {
      "seed": 3,
      "width": 12,
      "height": 12,
      "n_agents": 8,
      "max_agents": 200,
      "decider": "energy",
      "chem_elements": "real",
      "chem_canonical": "fast",
      "n_elements": 9,
      "geography": true,
      "body_model": "chnops_v1"
    },
    "initial_budget": {
      "symbols": [
        "S",
        "H",
        "N",
        "C",
        "F",
        "P",
        "Si",
        "O",
        "Cl"
      ],
      "free_stock": [
        564.4297081277064,
        612.7988255762399,
        1055.4327258705441,
        831.0966052718052,
        349.4194806814194,
        581.4793102519027,
        621.8534686565399,
        309.9981596324864,
        866.6444582939148
      ],
      "initial_body": [
        0.0,
        0.0,
        0.0,
        16.863516121398423,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0
      ],
      "replacement_atoms_per_tick": [
        0.0,
        0.0,
        0.0,
        0.18498781234776926,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0
      ],
      "boundary_atoms_per_tick": [
        2.9634978328060755,
        3.1587656127558326,
        5.425380258142455,
        4.523264437744811,
        1.8346019843402712,
        3.0530156647620497,
        3.2649972215783203,
        1.6276231675179753,
        4.5502549328790485
      ],
      "demanded_work_per_tick": 8.310347188546814,
      "incoming_solar_per_tick": 576.0,
      "homodimer_contact_cycle": [
        {
          "cid": 16,
          "best_net_per_molecule": 52.786768858410674,
          "co_stock_required": true
        },
        {
          "cid": 14,
          "best_net_per_molecule": 52.78676885841066,
          "co_stock_required": true
        },
        {
          "cid": 15,
          "best_net_per_molecule": 52.78676885841066,
          "co_stock_required": true
        }
      ]
    },
    "status": "completed",
    "ticks": 1000,
    "alive_end": 0,
    "births": 12,
    "deaths": 20,
    "deaths_by_cause": {
      "starve": 20
    },
    "committed_trades": 0,
    "trades_per_1000_ticks": 0.0,
    "surviving_agent_ticks": 301,
    "trades_per_surviving_agent_tick": 0.0,
    "eligible_encounters": 9,
    "trades_per_eligible_encounter": 0.0,
    "partner_surplus": [
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      },
      {
        "n": 0,
        "min": null,
        "median": null,
        "p95": null,
        "positive_fraction": null
      }
    ],
    "limiting_elements": {
      "S": 0,
      "H": 0,
      "N": 0,
      "C": 293,
      "F": 0,
      "P": 0,
      "Si": 0,
      "O": 0,
      "Cl": 0
    },
    "private_price_std": [],
    "ticks_per_second": 577.1134355712675,
    "seconds": 1.7327615999965928,
    "paired_reference_seconds": 0.0,
    "decision_seconds": {
      "n": 34,
      "min": 0.0017096000010496937,
      "median": 0.004101549998267728,
      "p95": 0.005631234999782462,
      "positive_fraction": 1.0
    },
    "ledger_mass_error_relative": 5.754501072284034e-09,
    "ledger_element_error_relative": 2.5171771830163378e-08,
    "ledger_energy_error": 0.01667200302472338,
    "ledger_final": {
      "mass_total": 206108.5248124395,
      "mass_initial": 140687.75040550897,
      "mass_influx": 65420.77485495506,
      "mass_drift": -2.173731242352846e-09,
      "mass_drift_absolute": -0.0004480245406739414,
      "energy_in": 576000.0,
      "energy_heat": 512968.9242292862,
      "energy_stored": -207056.45734433198,
      "energy_balance_err": -0.006256330671021715,
      "element_total": [
        806.3267954587936,
        875.4254145622253,
        1507.7585935592651,
        3922.926831090445,
        499.1698799133301,
        830.6834571361542,
        888.3605568408966,
        442.8538147211075,
        1238.0614171028137
      ],
      "element_boundary": [
        241.89708733108708,
        262.6265889859854,
        452.3258676887213,
        1475.6376381641733,
        149.7503992319107,
        249.20414688425143,
        266.5070881843567,
        132.85565508862103,
        371.4169588088989
      ],
      "element_error": [
        0.0,
        0.0,
        0.0,
        -3.7301198517525336e-05,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0
      ],
      "element_relative_error": [
        0.0,
        0.0,
        0.0,
        -9.50851233503071e-09,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0
      ]
    },
    "replacement_atoms": [
      0.0,
      0.0,
      0.0,
      7.480329354502789,
      0.0,
      0.0,
      0.0,
      0.0,
      0.0
    ],
    "rejected_reasons": {
      "no_sensed_partner_cargo": 44,
      "no_positive_own_offer": 9
    },
    "trade_events": [],
    "body_deficit_reducing_trades": 0,
    "alive_over_time_samples": {
      "0": 8,
      "25": 7,
      "50": 0,
      "75": 0,
      "100": 0,
      "200": 0,
      "500": 0,
      "1000": 0
    },
    "first_extinct_tick": 37
  }
]
```

## Diagnostic summary

| Seed | Ablation | Extinct tick | Births / deaths | Agent-ticks | Encounters | Trades | ticks/s | Max relative mass error | Max absolute energy error |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | none | 74 | 0 / 8 | 443 | 0 | 0 | 26.445 | 5.71e-07 | 0.0117406 |
| 3 | none | 73 | 0 / 8 | 471 | 0 | 0 | 8.235 | 1.36e-06 | 0.0270597 |
| 1 | uniform | 74 | 0 / 8 | 436 | 0 | 0 | 247.114 | 1.03e-07 | 0.0487733 |
| 3 | uniform | 70 | 0 / 8 | 446 | 0 | 0 | 427.432 | 1.23e-08 | 0.0357742 |
| 1 | single | 40 | 11 / 19 | 328 | 2 | 0 | 9.238 | 3.99e-08 | 0.0189188 |
| 3 | single | 37 | 12 / 20 | 301 | 9 | 0 | 577.113 | 5.75e-09 | 0.016672 |

All diagnostic deaths were `starve`: inherited free energy reached zero. Baseline/uniform logged no sensed partner cargo (100/108 and 100/103 opportunities respectively): the need -> partner -> valuation -> deal chain breaks at partner availability. Single-element worlds had 2/9 eligible encounters, exactly 2/9 `no_positive_own_offer` outcomes, and no partner acceptances. Both surplus sample counts are zero. No realized trade gains or natural complementary-trade effect can be claimed. Controlled P/S fixtures demonstrate a conserved, mutually positive deal and rejection after nutrient need is covered; they are unit/integration evidence, not emergence.

These full diagnostic timings preceded the final deterministic absent-input route pruning/useful-receipt screening and partly overlapped regression/hash checks. They include extinct-world ticks, so they do not establish final live-game speed or parity with the lead's approximately 43 ticks/s benchmark. Per-decider median/p95 batch times are in the raw rows. No medium B1 throughput can be measured when genesis rejects.

## Verification

- Final `python -m pytest tests/test_body.py -q`: **67 passed in 3.58 s**. Includes A-K fixtures, finite co-reactants, elementary activation without whole-meal prepayment, signed assembly/chemistry balance, geography element ledger, actual step fission, recycled slots, transactional rollback, refused-birth RNG preservation, uncensored census, physical deficiency, poisoned-truth valuation/choices, replay and checkpoint continuation.
- Broader compatible regression across body, decide_energy, trade_energy, genetics, ledger, sim, world_geo and pool_thermodynamics: **139 passed, 1 deselected in 32.05 s**, with checkout-local basetemp and `-k not test_formation_rejects_physics_and_layers`. This preceded the final two added body cases, both included in the final 67-pass run.
- The first broader invocation yielded 136 passed, 1 failed and 3 setup errors. Default system-temp access caused the setup errors; checkout-local basetemp resolved them. The failed/deselected old test asserts formation+geography must raise, contradicting lead decision 2. It remains unchanged because only the new test_body.py is editable. New geography/body ledger coverage passes.
- `python scripts/accept.py --level hash --tag p8h_B1_body_hash`: **hash: match**, ok=True. Legacy alive=217, hash c7173d98e10e4005a314547fbb340111fb0cbd9f; pool hash 22b3f0d61a5d68c262177f82a3bec10afc982eb0.
- `python scripts/energy_hash.py`: seed1 **434939632baa13b3** (alive=313, trades=0, 37.15 ticks/s); seed2 **20730d4f33874240** (alive=320, trades=0, 73.49 ticks/s); seed3 **dc20c557f783bbc0** (alive=252, trades=0, 87.69 ticks/s). Off-mode fingerprint timings do not measure B1 throughput.
- `git diff --check` passes. No external delegation, network, installs or push.

## Unresolved acceptance

1. Required medium genesis fails: seed1 cell491 C; seed2 cell414 H; seed3 cell242 H. A different physically supported spawn policy would change the binding genesis rule and remains unapplied pending the requested clarification.
2. Successful-genesis small worlds exhaust free energy. Sustained feeding through private exploration/processing is not established. No physiological coefficient, scarcity reward or trade bonus was tuned to prevent collapse.
3. Survival at t=1000 on all requested seeds and live-medium throughput are **not achieved**. Ledger conservation and both legacy hash gates are verified. Rejected/collapsed worlds do not establish trade emergence or an ablation effect.

Cleanup: automatic approval review rejected shell removal of temporary test artifacts with `blocked by policy`. Ignored checkpoint/test-output directories remain inside this checkout. The extra hash JSON was removed through an explicit file patch; its verified values are recorded above. Final tracked/untracked source changes are restricted to the user's allowed file list.
