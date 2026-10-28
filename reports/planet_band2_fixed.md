# Planet Simulation Report: Seed 1

## Execution Status
- **Tick**: 130 / 300 (dt: 10 ticks)
- **Time Elapsed**: 47.17 s
- **Performance**: Recent TPS: 2.24 | Overall TPS: 2.76
- **Population**: 1157 alive / 4000 max capacity (Initial: 2000)
- **Geography/Planet Layer**: PlanetLayer
- **Land Cells**: 4641 / 16200 (28.6% land)
- **Total Planet Capacity**: 1151087.9

## Population by Continent
Continents identified via 4-connected flood-fill on planetary land mask (wrapping longitude across the date line):

| Continent | Land Cells (Area %) | Alive Population | Pop Share (%) | Density (agents/cell) |
|---|---|---|---|---|
| Continent 1 | 3888 (83.8%) | 837 | 72.3% | 0.215 |
| Continent 2 | 378 (8.1%) | 201 | 17.4% | 0.532 |
| Continent 3 | 131 (2.8%) | 20 | 1.7% | 0.153 |
| Continent 4 | 101 (2.2%) | 51 | 4.4% | 0.505 |
| Continent 5 | 66 (1.4%) | 29 | 2.5% | 0.439 |
| Continent 6 | 32 (0.7%) | 6 | 0.5% | 0.188 |
| Continent 7 | 12 (0.3%) | 6 | 0.5% | 0.500 |
| Continent 8 | 7 (0.2%) | 0 | 0.0% | 0.000 |
| Continent 9 | 5 (0.1%) | 2 | 0.2% | 0.400 |
| Continent 10 | 3 (0.1%) | 0 | 0.0% | 0.000 |

## Emergent Tribes & Social Groups
- **Tribe Layer**: Active (TribeLayer)
- **Tribe Count**: 344.0
- **Size Distribution**: Median = 2.0, P90 = 9.0, Max = 35.0
- **In-Group Bond Share**: 0.5794143744454303
- **Kin Bond Share**: 0.024179236912156166
- **Bond Turnover**: 0.013180639585133967

## Violence and Trade
- **Total Trades**: 37
- **Between-Group Trade Share**: 1.000
- **Violent Deaths**: 16 (1.8% of all deaths)
- **Between-Group Seizure/Violence Share**: 0.636

## Vital Rates
- **Cumulative Births**: 64 (Recent interval: 15)
- **Cumulative Deaths**: 907 (Recent interval: 101, Violent: 1)
- **Birth Rate**: 0.001250 per agent/tick (1.50 births/tick)
- **Death Rate**: 0.008417 per agent/tick (10.10 deaths/tick)
- **Violent Death Rate**: 0.000083 per agent/tick
- **Net Population Change (interval)**: -86
