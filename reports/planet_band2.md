# Planet Simulation Report: Seed 1

## Execution Status
- **Tick**: 300 / 300 (dt: 10 ticks)
- **Time Elapsed**: 118.08 s
- **Performance**: Recent TPS: 2.43 | Overall TPS: 2.54
- **Population**: 265 alive / 4000 max capacity (Initial: 2000)
- **Geography/Planet Layer**: PlanetLayer
- **Land Cells**: 4641 / 16200 (28.6% land)
- **Total Planet Capacity**: 378734.1

## Population by Continent
Continents identified via 4-connected flood-fill on planetary land mask (wrapping longitude across the date line):

| Continent | Land Cells (Area %) | Alive Population | Pop Share (%) | Density (agents/cell) |
|---|---|---|---|---|
| Continent 1 | 3888 (83.8%) | 169 | 63.8% | 0.043 |
| Continent 2 | 378 (8.1%) | 73 | 27.5% | 0.193 |
| Continent 3 | 131 (2.8%) | 10 | 3.8% | 0.076 |
| Continent 4 | 101 (2.2%) | 6 | 2.3% | 0.059 |
| Continent 5 | 66 (1.4%) | 4 | 1.5% | 0.061 |
| Continent 6 | 32 (0.7%) | 0 | 0.0% | 0.000 |
| Continent 7 | 12 (0.3%) | 2 | 0.8% | 0.167 |
| Continent 8 | 7 (0.2%) | 0 | 0.0% | 0.000 |
| Continent 9 | 5 (0.1%) | 0 | 0.0% | 0.000 |
| Continent 10 | 3 (0.1%) | 0 | 0.0% | 0.000 |
| Ocean / Off-Continent | 0 (0.0%) | 1 | 0.4% | N/A |

## Emergent Tribes & Social Groups
- **Tribe Layer**: Active (TribeLayer)
- **Tribe Count**: 87.0
- **Size Distribution**: Median = 2.0, P90 = 7.400000000000006, Max = 12.0
- **In-Group Bond Share**: 0.7970588235294118
- **Kin Bond Share**: 0.23676470588235293
- **Bond Turnover**: 0.005188679245283019

## Violence and Trade
- **Total Trades**: 40
- **Between-Group Trade Share**: 0.795
- **Violent Deaths**: 23 (1.2% of all deaths)
- **Between-Group Seizure/Violence Share**: 0.713

## Vital Rates
- **Cumulative Births**: 111 (Recent interval: 6)
- **Cumulative Deaths**: 1846 (Recent interval: 7, Violent: 0)
- **Birth Rate**: 0.002260 per agent/tick (0.60 births/tick)
- **Death Rate**: 0.002637 per agent/tick (0.70 deaths/tick)
- **Violent Death Rate**: 0.000000 per agent/tick
- **Net Population Change (interval)**: -1
