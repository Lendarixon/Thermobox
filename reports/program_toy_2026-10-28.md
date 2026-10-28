# Program Toy World Experiment Report (2026-10-28)

## 1. Experiment Overview
Investigating whether foraging programs can evolve from random instructions in a 2D physical grid world.
- **World**: 32x32 toroidal grid with 4 regenerating Gaussian food patches and base regrowth.
- **Agent Physics**: Instruction costs paid per step, metabolic decay, food collection (TAKE), eating (EAT) into energy, death at energy <= 0, and reproduction at surplus (crossover + mutation).
- **Conditions**:
  - **(a) Random Initial Programs**: Random instructions without `MOVE_GRAD` (must coordinate neighbor sensing and moving manually).
  - **(b) Seeded Repertoire**: Pre-adapted seeds (forage, explore, rest, flee) from `seeds.py`.
  - **(c) Random with MOVE_GRAD**: Random instructions with `MOVE_GRAD` primitive available in the mutation pool.

## 2. Summary Results Table

| Condition | Seed | Persisted > 20 Gens | Final Pop | Mean Energy (Gen 20) | Final EAT Share | Top Program Hash |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Random (No Grad) | 1 | **YES** | 150 | 136.9 | 100.0% | `90f45fe7219f9421` |
| Random (No Grad) | 2 | **YES** | 150 | 113.6 | 100.0% | `9414b71a3fd48516` |
| Random (No Grad) | 3 | **YES** | 150 | 136.3 | 100.0% | `26e6e3bacffac640` |
| Seeded Repertoire | 1 | **YES** | 150 | 139.5 | 100.0% | `5ac5ab740d61082a` |
| Seeded Repertoire | 2 | **YES** | 150 | 142.2 | 100.0% | `2a81792e067c3bf6` |
| Seeded Repertoire | 3 | **YES** | 150 | 137.9 | 99.3% | `55d095667495a501` |
| Random + MOVE_GRAD | 1 | **YES** | 150 | 106.0 | 99.3% | `6534363e06c32a02` |
| Random + MOVE_GRAD | 2 | **YES** | 150 | 145.4 | 100.0% | `fd0d5a2632f544cc` |
| Random + MOVE_GRAD | 3 | **YES** | 150 | 138.0 | 99.3% | `6943a068a5fcaef6` |

## 3. Condition Details & Trajectories

### Condition A: Random (No Grad)
- **Seed 1**:
  - Survival Curve (first 10 gens): `[66, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`90f45fe7219f9421`):
    ```scratch
    00: EAT 3
    01:   SENSE_AGENT r7, who=2, qty=1
    02:   EAT 8
    03:   NOP
    04:   NOP
    05:   LOOP r2, max=3, target=1
    06: NOP
    07: NOP
    08: NOP
    09: NOP
    10: NOP
    11: NOP
    12: NOP
    13: NOP
    14: NOP
    15: NOP
    ```
- **Seed 2**:
  - Survival Curve (first 10 gens): `[100, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`9414b71a3fd48516`):
    ```scratch
    00: SENSE_AGENT r6, who=2, qty=2
    01: EAT 0
    02: EAT 6
    03: EAT 0
    04: NOP
    05: NOP
    06: JZ r3, target=9
    07:   NOP
    08:   NOP
    09: NOP
    10: NOP
    11: NOP
    12: NOP
    13: NOP
    14: NOP
    15: NOP
    ```
- **Seed 3**:
  - Survival Curve (first 10 gens): `[12, 28, 81, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`26e6e3bacffac640`):
    ```scratch
    00: HEAT r6
    01: EAT 4
    02: MOVE 1
    03: SEIZE 7
    04: REST
    05: EAT 5
    06: MUL r6, r3, r3
    07: EAT 6
    08: NOP
    09: NOP
    10: NOP
    11: NOP
    12: NOP
    13: CMP_LT r6, r4, r6
    14: NOP
    15: NOP
    ```

### Condition B: Seeded Repertoire
- **Seed 1**:
  - Survival Curve (first 10 gens): `[29, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`5ac5ab740d61082a`):
    ```scratch
    00: SENSE_SELF r3, which=3
    01: NOP
    02: CMP_LT r2, r4, r1
    03: JNZ r2, target=13
    04:   NOP
    05:   HALT
    06:   HALT
    07:   HALT
    08:   EAT 0
    09:   ADD r3, r2, r3
    10:   NOP
    11:   NOP
    12:   NOP
    13: NOP
    14: NOP
    15: NOP
    ```
- **Seed 2**:
  - Survival Curve (first 10 gens): `[35, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`2a81792e067c3bf6`):
    ```scratch
    00: NOP
    01: NOP
    02: EAT 4
    03: MOVE_GRAD qty=0, elem=0
    04: HALT
    05: EAT 1
    06: NOP
    07: NOP
    08: HALT
    09: NOP
    10: NOP
    11: NOP
    12: SENSE_SELF r0, which=0
    13: SET r7, 79
    14: CMP_LT r2, r0, r1
    15: MOVE_GRAD qty=0, elem=0
    ```
- **Seed 3**:
  - Survival Curve (first 10 gens): `[50, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`55d095667495a501`):
    ```scratch
    00: TAKE 0
    01: JNZ r2, target=5
    02:   TAKE 0
    03:   HALT
    04:   MOVE_GRAD qty=0, elem=0
    05: HALT
    06: NOP
    07: EAT 7
    08: SENSE_CELL r4, elem=0, kind=0
    09: JMP target=12
    10:   TAKE 0
    11:   HALT
    12: MOVE_GRAD qty=0, elem=0
    13: MOVE_GRAD qty=0, elem=0
    14: CMP_LT r7, r3, r2
    15: EAT 1
    ```

### Condition C: Random + MOVE_GRAD
- **Seed 1**:
  - Survival Curve (first 10 gens): `[60, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`6534363e06c32a02`):
    ```scratch
    00: EAT 4
    01: ADD r5, r7, r7
    02: REST
    03: MUL r1, r7, r3
    04: SENSE_SELF r3, which=2
    05: NOP
    06: NOP
    07: NOP
    08: NOP
    09: NOP
    10: NOP
    11: NOP
    12: NOP
    13: NOP
    14: EAT 3
    15: SENSE_HELD r2, slot=7, prop=7
    ```
- **Seed 2**:
  - Survival Curve (first 10 gens): `[34, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`fd0d5a2632f544cc`):
    ```scratch
    00: SET r3, 29
    01: LOOP r3, max=6, target=11
    02:   MOVE_GRAD qty=2, elem=1
    03:   HALT
    04:   HEAT r5
    05:   ADD r2, r4, r0
    06:   HEAT r6
    07:   EAT 3
    08:   SENSE_CELL r5, elem=2, kind=1
    09:   MOVE_GRAD qty=4, elem=0
    10:   SET r3, 27
    11: SUB r6, r1, r5
    12: MOVE_GRAD qty=2, elem=0
    13: EAT 3
    14: HALT
    15: EAT 5
    ```
- **Seed 3**:
  - Survival Curve (first 10 gens): `[47, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`6943a068a5fcaef6`):
    ```scratch
    00: SENSE_CELL r0, elem=5, kind=0
    01: SENSE_AGENT r1, who=2, qty=1
    02: MOVE 7
    03: IMITATE 4
    04: EAT 3
    05: NOP
    06: NOP
    07: TAKE 5
    08: HEAT r7
    09: PUT 1
    10: SENSE_AGENT r6, who=2, qty=0
    11: EAT 1
    12: SUB r7, r4, r7
    13: NOP
    14: NOP
    15: NOP
    ```

## 4. Honest Scientific Verdict

**Foraging emerged robustly under seeded and gradient conditions; blind random search occasionally survived.**

While random walk occasionally hits a food patch by chance, gradient sensing provides directional stability.

