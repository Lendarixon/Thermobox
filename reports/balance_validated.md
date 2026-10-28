# Thermobox metrics

Snapshots: 135

| Metric | Latest value |
| --- | ---: |
| tick | 3200 |
| n_alive | 2000 |
| mass_total | 10818270.463470623 |
| mass_drift | -9.05963381845504 |
| energy_total | 1042674.8815746702 |
| energy_balance_err | 1.5274251267546788 |
| n_compounds | 1306 |
| assembly_max | 4 |
| new_classes_window | 0 |
| gini_energy | 0.18237012455076984 |
| price_cv_cells | 0.18014235796016545 |
| deaths_violence_frac | 0.0 |
| deaths_total | 21 |
| births | 21 |
| pollution_index | 89.32459454627556 |
| belief_accuracy | 0.9993072562001578 |
| novelty_spread_ticks | 805.2 |
| gene_diversity | 0.06395943922457713 |
| most_traded_share | 0.2408235376234154 |
| mean_age | 536.414 |

Diagnostic windows (cumulative counts; window energy flows and deaths):

```json
[
  {
    "tick": 1000,
    "alive": 2000,
    "minimum_alive": 1000,
    "births": 2606,
    "deaths": 1606,
    "trades": 2236,
    "trades_window": 2236,
    "causes": {
      "violence": 2,
      "starve": 1371,
      "age": 233
    },
    "flow": {
      "environment_capture_net": 2727910.9232965065,
      "environment_heat": 6488089.076703496,
      "explicit_payments_heat": 30018.786694332957,
      "reaction_store_debit": 8604.6220703125,
      "reaction_heat": 7416.484320542626,
      "food_assimilated": 2045736.336575439,
      "food_units_consumed": 789935.5590220913,
      "assimilation_heat": 426247.94091847894,
      "death_store_heat": 13785.515600204468,
      "birth_heat": 5212.0,
      "total_heat": 8914241.84919641,
      "metabolism_combat_overflow_heat": 1957257.5605595591
    },
    "food_world": 20502.955078125,
    "food_occupied_mean": 8.266402244567871,
    "occupied_food_lt_one": 0.099,
    "inventory_mean": 2.811469316482544,
    "carry_mean": 11.707482352941177,
    "energy_quantiles": [
      1.694683313369751,
      46.675597190856934,
      61.79224967956543,
      71.91220092773438,
      95.71902465820312
    ],
    "pollution": 24.736261943787827,
    "compounds": 879,
    "violent_deaths": 2,
    "discovered": 114,
    "chemistry_plateau": false,
    "max_generation": 5,
    "ledger": {
      "mass_total": 9588936.858405527,
      "mass_initial": 6335892.38295579,
      "mass_influx": 3253045.4956590715,
      "mass_drift": -1.0639440443826065e-07,
      "mass_drift_absolute": -1.0202093347907066,
      "energy_in": 9216000.0,
      "energy_heat": 8914241.84919641,
      "energy_stored": 433164.3668218409,
      "energy_balance_err": 0.05335938511416316
    }
  },
  {
    "tick": 2000,
    "alive": 2000,
    "minimum_alive": 1000,
    "births": 5281,
    "deaths": 4281,
    "trades": 5568,
    "trades_window": 3332,
    "causes": {
      "violence": 1,
      "starve": 1792,
      "age": 882
    },
    "flow": {
      "environment_capture_net": 2779435.892713448,
      "environment_heat": 6436564.107286565,
      "explicit_payments_heat": 71636.26093897321,
      "reaction_store_debit": 8811.162731170654,
      "reaction_heat": 7885.077084792778,
      "food_assimilated": 2165555.4021676406,
      "food_units_consumed": 795070.9563357681,
      "assimilation_heat": 322501.13489969255,
      "death_store_heat": 52491.47265648842,
      "birth_heat": 5350.0,
      "total_heat": 8920512.12438568,
      "metabolism_combat_overflow_heat": 2076575.5441756556
    },
    "food_world": 16933.5546875,
    "food_occupied_mean": 7.916622161865234,
    "occupied_food_lt_one": 0.1265,
    "inventory_mean": 2.712292432785034,
    "carry_mean": 11.767686274509805,
    "energy_quantiles": [
      2.557889461517334,
      49.77686595916748,
      64.24679565429688,
      73.5893497467041,
      99.70328521728516
    ],
    "pollution": 55.51267792823404,
    "compounds": 1115,
    "violent_deaths": 3,
    "discovered": 136,
    "chemistry_plateau": false,
    "max_generation": 10,
    "ledger": {
      "mass_total": 10182095.002478074,
      "mass_initial": 6335892.38295579,
      "mass_influx": 3846206.423163567,
      "mass_drift": -3.735616157776865e-07,
      "mass_drift_absolute": -3.8036412820219994,
      "energy_in": 18432000.0,
      "energy_heat": 17834753.97358209,
      "energy_stored": 728651.977657753,
      "energy_balance_err": 0.31813779193907976
    }
  },
  {
    "tick": 3000,
    "alive": 2000,
    "minimum_alive": 1000,
    "births": 7872,
    "deaths": 6872,
    "trades": 10209,
    "trades_window": 4641,
    "causes": {
      "violence": 1,
      "starve": 1754,
      "age": 836
    },
    "flow": {
      "environment_capture_net": 2567922.4641581336,
      "environment_heat": 6648077.535841875,
      "explicit_payments_heat": 70227.31352597715,
      "reaction_store_debit": 8191.02063369751,
      "reaction_heat": 7393.298554360867,
      "food_assimilated": 2061843.33593758,
      "food_units_consumed": 734583.3442896158,
      "assimilation_heat": 236875.5075950846,
      "death_store_heat": 50233.98268169165,
      "birth_heat": 5182.0,
      "total_heat": 8944223.971989512,
      "metabolism_combat_overflow_heat": 1976468.316472215
    },
    "food_world": 16471.40234375,
    "food_occupied_mean": 8.082779884338379,
    "occupied_food_lt_one": 0.152,
    "inventory_mean": 2.8492777347564697,
    "carry_mean": 11.783372549019608,
    "energy_quantiles": [
      0.7652537822723389,
      51.876933097839355,
      66.54079818725586,
      75.10411834716797,
      98.26103973388672
    ],
    "pollution": 82.95556654574428,
    "compounds": 1265,
    "violent_deaths": 4,
    "discovered": 145,
    "chemistry_plateau": false,
    "max_generation": 11,
    "ledger": {
      "mass_total": 10714849.896321604,
      "mass_initial": 6335892.38295579,
      "mass_influx": 4378965.758668872,
      "mass_drift": -7.695205058388147e-07,
      "mass_drift_absolute": -8.245303057134151,
      "energy_in": 27648000.0,
      "energy_heat": 26778977.9455716,
      "energy_stored": 1000426.9422736682,
      "energy_balance_err": 1.3815323642920703
    }
  },
  {
    "tick": 3200,
    "alive": 2000,
    "minimum_alive": 1000,
    "births": 8396,
    "deaths": 7396,
    "trades": 11791,
    "trades_window": 1582,
    "causes": {
      "violence": 0,
      "starve": 355,
      "age": 169
    },
    "flow": {
      "environment_capture_net": 483274.6334450245,
      "environment_heat": 1359925.3665549383,
      "explicit_payments_heat": 14130.404455466953,
      "reaction_store_debit": 1850.0277519226074,
      "reaction_heat": 1654.7750532627106,
      "food_assimilated": 393877.66373774596,
      "food_units_consumed": 138533.9480877798,
      "assimilation_heat": 39632.48530871421,
      "death_store_heat": 10257.799667835236,
      "birth_heat": 1048.0,
      "total_heat": 1800951.9148062356,
      "metabolism_combat_overflow_heat": 384560.88343385345
    },
    "food_world": 12552.4296875,
    "food_occupied_mean": 5.76120662689209,
    "occupied_food_lt_one": 0.217,
    "inventory_mean": 2.542079210281372,
    "carry_mean": 11.761662745098038,
    "energy_quantiles": [
      0.2248205840587616,
      46.034626960754395,
      62.07662582397461,
      71.88126373291016,
      96.186279296875
    ],
    "pollution": 89.32459454627556,
    "compounds": 1306,
    "violent_deaths": 4,
    "discovered": 147,
    "chemistry_plateau": false,
    "max_generation": 12,
    "ledger": {
      "mass_total": 10818270.46347061,
      "mass_initial": 6335892.38295579,
      "mass_influx": 4482387.140148652,
      "mass_drift": -8.374375806442889e-07,
      "mass_drift_absolute": -9.059633830562234,
      "energy_in": 29491200.0,
      "energy_heat": 28579929.860377837,
      "energy_stored": 1042674.8815746702,
      "energy_balance_err": 1.5274251267546788
    }
  }
]
```
