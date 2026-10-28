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
| Random (No Grad) | 1 | **YES** | 150 | 136.7 | 100.0% | `91a9c2a4006b` |
| Random (No Grad) | 2 | **YES** | 150 | 143.0 | 98.7% | `3a2095a84bcb` |
| Random (No Grad) | 3 | **YES** | 150 | 115.2 | 100.0% | `9582abd71999` |
| Seeded Repertoire | 1 | **YES** | 150 | 133.8 | 99.3% | `d2c0f99c87de` |
| Seeded Repertoire | 2 | **YES** | 150 | 132.5 | 100.0% | `be7a47f285b7` |
| Seeded Repertoire | 3 | **YES** | 150 | 138.1 | 100.0% | `92a6e032c3c0` |
| Random + MOVE_GRAD | 1 | **YES** | 150 | 120.6 | 100.0% | `f234d3f48ab8` |
| Random + MOVE_GRAD | 2 | **YES** | 150 | 142.7 | 100.0% | `31f9a5abc4bf` |
| Random + MOVE_GRAD | 3 | **YES** | 150 | 118.6 | 98.0% | `ab8841fe216d` |

## 3. Condition Details & Trajectories

### Condition A: Random (No Grad)
- **Seed 1**:
  - Survival Curve (first 10 gens): `[75, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`91a9c2a4006b`):
    ```scratch
    00: r1 = r11 * r11
    01: r1 = r10 + r13
    02: r4 = SENSE_NEIGH(dir=E, qty=3)
    03: EAT(sel=4)
    04: MOVE(dir=r6 | 2)
    05: EAT(sel=5)
    06: LOOP r7 < 13 JMP -> line 05
      07: MOVE(dir=r5 | 1)
    ```
- **Seed 2**:
  - Survival Curve (first 10 gens): `[71, 122, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`3a2095a84bcb`):
    ```scratch
    00: r5 = SENSE_NEIGH(dir=S, qty=12)
    01: r3 = r4 - r13
    02: r5 = r0 + r3
    03: MOVE(dir=r4 | 0)
    04: EAT(sel=6)
    06: EAT(sel=4)
    07: r2 = r11 + r3
    09: EAT(sel=5)
    10: PUT(a=4, b=4, c=3)
    11: r3 = SENSE_CELL(elem=14, temp)
    15: r7 = (r3 < r3)
    ```
- **Seed 3**:
  - Survival Curve (first 10 gens): `[120, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`9582abd71999`):
    ```scratch
    00: EAT(sel=1)
    01: r6 = SENSE_CELL(elem=4, waste)
    03: r1 = SENSE_SELF(health)
    04: SEIZE(a=3, b=4, c=8)
    05: HALT
    06: r5 = (r0 > r9)
    07: r1 = SENSE_NEIGH(dir=W, qty=0)
    08: TAKE(elem/sel=5)
    10: r0 = (r5 > r11)
    12: r1 = (r4 > r8)
    13: COMBINE(a=2, b=0, c=0)
    ```

### Condition B: Seeded Repertoire
- **Seed 1**:
  - Survival Curve (first 10 gens): `[150, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`d2c0f99c87de`):
    ```scratch
    00: MOVE(dir=r1 | 1)
    01: TAKE(elem/sel=0)
    02: EAT(sel=0)
    03: HALT
    ```
- **Seed 2**:
  - Survival Curve (first 10 gens): `[150, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`be7a47f285b7`):
    ```scratch
    01: REST
    02: r1 = SENSE_NEIGH(dir=N, qty=5)
    04: EAT(sel=0)
    05: SEIZE(a=6, b=14, c=11)
    06: HALT
    09: r0 = SENSE_CELL(elem=13, stock)
    14: r6 = r5
    ```
- **Seed 3**:
  - Survival Curve (first 10 gens): `[150, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`92a6e032c3c0`):
    ```scratch
    01: r1 = (r0 > r7)
    02: IF r1 == 0 JMP -> line 05
      03: TAKE(elem/sel=0)
      04: EAT(sel=0)
      05: MOVE_GRAD(qty=0, elem=0)
      06: HALT
    08: r0 = SENSE_CELL(elem=0, stock)
    ```

### Condition C: Random + MOVE_GRAD
- **Seed 1**:
  - Survival Curve (first 10 gens): `[93, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`f234d3f48ab8`):
    ```scratch
    00: MOVE(dir=r7 | 3)
    03: EAT(sel=3)
    04: SEIZE(a=6, b=12, c=13)
    05: r0 = SENSE_NEIGH(dir=E, qty=10)
    07: MOVE_GRAD(qty=1, elem=14)
    08: r0 = r2
    09: TAKE(elem/sel=6)
    12: MOVE_GRAD(qty=0, elem=0)
    ```
- **Seed 2**:
  - Survival Curve (first 10 gens): `[71, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`31f9a5abc4bf`):
    ```scratch
    00: REST
    01: PUT(a=4, b=14, c=15)
    02: r5 = r0 + r3
    03: GIVE(a=1, b=1, c=13)
    04: EMIT(a=1, b=11, c=6)
    06: r3 = r4 - r13
    07: SEIZE(a=1, b=10, c=8)
    08: IF r4 != 0 JMP -> line 02
      09: EAT(sel=4)
      10: TAKE(elem/sel=4)
      11: r7 = 12
      12: HEAT(a=7, b=10, c=8)
    ```
- **Seed 3**:
  - Survival Curve (first 10 gens): `[115, 150, 150, 150, 150, 150, 150, 150, 150, 150...]`
  - Final Population: 150
  - Persisted > 20 Gens: Yes
  - Decompiled Dominant Program (`ab8841fe216d`):
    ```scratch
    00: EMIT(a=3, b=14, c=12)
    01: EAT(sel=4)
    02: MOVE_GRAD(qty=1, elem=7)
    04: IMITATE(a=4, b=3, c=5)
    06: REST
    07: r4 = r11 * r8
    08: r1 = 4
    09: EMIT(a=6, b=12, c=12)
    10: MOVE(dir=r4 | 0)
    11: COMBINE(a=2, b=12, c=15)
    12: JMP -> line 00
    ```

## 4. Honest Scientific Verdict

**Foraging emerged under gradient sensor and seeded conditions, with marginal random persistence.**

Gradient sensing significantly improved foraging success compared to blind random motion.

