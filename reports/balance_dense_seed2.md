# Thermobox metrics

Snapshots: 135

| Metric | Latest value |
| --- | ---: |
| tick | 3200 |
| n_alive | 72 |
| mass_total | 299528.3796761825 |
| mass_drift | -0.21733602997846901 |
| energy_total | 62039.75039419233 |
| energy_balance_err | -0.09083739916241029 |
| n_compounds | 318 |
| assembly_max | 5 |
| new_classes_window | 0 |
| gini_energy | 0.1795837989001341 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 6 |
| pollution_index | 27.39282334709201 |
| belief_accuracy | 1.0 |
| novelty_spread_ticks | 987.3 |
| gene_diversity | 0.03778752203420099 |
| most_traded_share | 0.9793164942189005 |
| mean_age | 444.55555555555554 |

Diagnostic windows (cumulative counts; window energy flows and deaths):

```json
[
  {
    "tick": 1000,
    "alive": 88,
    "minimum_alive": 60,
    "births": 152,
    "deaths": 124,
    "trades": 34,
    "trades_window": 34,
    "causes": {
      "starve": 118,
      "age": 6
    },
    "flow": {
      "environment_capture_net": 118155.34385949984,
      "environment_heat": 137844.6561405002,
      "explicit_payments_heat": 1227.0323012140034,
      "food_assimilated": 84803.94565125555,
      "food_units_consumed": 24675.19252652675,
      "assimilation_heat": 16144.413551090774,
      "reaction_store_debit": 230.49387741088867,
      "reaction_heat": 174.64078482003606,
      "death_store_heat": 325.64294052124023,
      "birth_heat": 304.0,
      "total_heat": 238280.8730674664,
      "metabolism_combat_overflow_heat": 82586.13028984137
    },
    "food_world": 418.7818298339844,
    "food_occupied_mean": 5.484034538269043,
    "occupied_food_lt_one": 0.18181818181818182,
    "inventory_mean": 2.0001707077026367,
    "carry_mean": 13.828877005347595,
    "energy_quantiles": [
      13.807564735412598,
      39.86487865447998,
      58.086530685424805,
      70.0026969909668,
      93.20986938476562
    ],
    "pollution": 8.689104313582805,
    "compounds": 214,
    "violent_deaths": 0,
    "discovered": 53,
    "chemistry_plateau": false,
    "max_generation": 4,
    "ledger": {
      "mass_total": 216037.30006299075,
      "mass_initial": 127027.88495707512,
      "mass_influx": 89009.53295767611,
      "mass_drift": -5.45515501938392e-07,
      "mass_drift_absolute": -0.11785176047123969,
      "energy_in": 256000.0,
      "energy_heat": 238280.8730674664,
      "energy_stored": 24161.439679418905,
      "energy_balance_err": 0.0020165705245744903
    }
  },
  {
    "tick": 2000,
    "alive": 102,
    "minimum_alive": 60,
    "births": 362,
    "deaths": 320,
    "trades": 187,
    "trades_window": 153,
    "causes": {
      "starve": 161,
      "age": 35
    },
    "flow": {
      "environment_capture_net": 111439.31391508991,
      "environment_heat": 144560.68608491018,
      "explicit_payments_heat": 3076.76110886049,
      "food_assimilated": 87160.28613387048,
      "food_units_consumed": 23228.85606519645,
      "assimilation_heat": 7864.0505654501885,
      "reaction_store_debit": 359.67393493652344,
      "reaction_heat": 275.878741990804,
      "death_store_heat": 2004.8234921693802,
      "birth_heat": 420.0,
      "total_heat": 240650.3830634275,
      "metabolism_combat_overflow_heat": 84453.00656221583
    },
    "food_world": 96.61115264892578,
    "food_occupied_mean": 1.3437191247940063,
    "occupied_food_lt_one": 0.5686274509803921,
    "inventory_mean": 1.2994556427001953,
    "carry_mean": 13.469588619761627,
    "energy_quantiles": [
      2.088318347930908,
      24.46824026107788,
      35.57829475402832,
      47.978458404541016,
      77.44479370117188
    ],
    "pollution": 17.669076949515073,
    "compounds": 278,
    "violent_deaths": 0,
    "discovered": 72,
    "chemistry_plateau": false,
    "max_generation": 9,
    "ledger": {
      "mass_total": 256759.70065061946,
      "mass_initial": 127027.88495707512,
      "mass_influx": 129731.98100844084,
      "mass_drift": -6.438502212027093e-07,
      "mass_drift_absolute": -0.16531489649787545,
      "energy_in": 512000.0,
      "energy_heat": 478931.2561308939,
      "energy_stored": 39511.08730357957,
      "energy_balance_err": -0.0286710176296765
    }
  },
  {
    "tick": 3000,
    "alive": 113,
    "minimum_alive": 53,
    "births": 578,
    "deaths": 525,
    "trades": 428,
    "trades_window": 241,
    "causes": {
      "starve": 181,
      "age": 24
    },
    "flow": {
      "environment_capture_net": 100195.98816509292,
      "environment_heat": 155804.01183490705,
      "explicit_payments_heat": 2125.537950419355,
      "food_assimilated": 77908.13393092714,
      "food_units_consumed": 20400.6494092847,
      "assimilation_heat": 5572.124990739918,
      "reaction_store_debit": 335.48586654663086,
      "reaction_heat": 230.73930536280386,
      "death_store_heat": 1232.7911639213562,
      "birth_heat": 432.0,
      "total_heat": 238307.24896414072,
      "metabolism_combat_overflow_heat": 74142.83488271158
    },
    "food_world": 112.79473114013672,
    "food_occupied_mean": 1.4071078300476074,
    "occupied_food_lt_one": 0.5663716814159292,
    "inventory_mean": 0.9163244366645813,
    "carry_mean": 13.548915495401697,
    "energy_quantiles": [
      1.8173612356185913,
      26.833511352539062,
      45.85560989379883,
      57.38010025024414,
      92.38121032714844
    ],
    "pollution": 26.149826738097786,
    "compounds": 318,
    "violent_deaths": 0,
    "discovered": 82,
    "chemistry_plateau": false,
    "max_generation": 12,
    "ledger": {
      "mass_total": 293376.05158463604,
      "mass_initial": 127027.88495707512,
      "mass_influx": 166348.375350409,
      "mass_drift": -7.114510488243704e-07,
      "mass_drift_absolute": -0.2087228480959311,
      "energy_in": 768000.0,
      "energy_heat": 717238.5050950346,
      "energy_stored": 57203.89050604369,
      "energy_balance_err": -0.0808376224085805
    }
  },
  {
    "tick": 3200,
    "alive": 72,
    "minimum_alive": 53,
    "births": 601,
    "deaths": 589,
    "trades": 447,
    "trades_window": 19,
    "causes": {
      "starve": 60,
      "age": 4
    },
    "flow": {
      "environment_capture_net": 18822.563706862216,
      "environment_heat": 32377.436293137784,
      "explicit_payments_heat": 309.1393113527447,
      "food_assimilated": 12822.206549227238,
      "food_units_consumed": 3359.689055778086,
      "assimilation_heat": 919.2806684613461,
      "reaction_store_debit": 17.57813262939453,
      "reaction_heat": 19.239066659356467,
      "death_store_heat": 168.767231464386,
      "birth_heat": 46.0,
      "total_heat": 46364.150111628114,
      "metabolism_combat_overflow_heat": 12693.054772016883
    },
    "food_world": 648.10400390625,
    "food_occupied_mean": 9.906794548034668,
    "occupied_food_lt_one": 0.027777777777777776,
    "inventory_mean": 3.153123378753662,
    "carry_mean": 13.041394335511981,
    "energy_quantiles": [
      16.186532974243164,
      51.010332107543945,
      70.77827835083008,
      78.94457054138184,
      100.46461486816406
    ],
    "pollution": 27.39282334709201,
    "compounds": 318,
    "violent_deaths": 0,
    "discovered": 83,
    "chemistry_plateau": false,
    "max_generation": 12,
    "ledger": {
      "mass_total": 299528.37967618275,
      "mass_initial": 127027.88495707512,
      "mass_influx": 172500.71205513738,
      "mass_drift": -7.255935891048729e-07,
      "mass_drift_absolute": -0.21733602974563837,
      "energy_in": 819200.0,
      "energy_heat": 763602.6552066627,
      "energy_stored": 62039.75039419233,
      "energy_balance_err": -0.09083739916241029
    }
  }
]
```
