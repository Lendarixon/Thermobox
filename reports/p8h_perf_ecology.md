Thermobox formation ecology performance — 2026-10-30

Run: `thermobox-playable-8h-20261030`. Baseline commit: `b075ffc386b557352552b429920ae6812ca4065c`.
Production changes are confined to `thermobox/ecology.py`; no physics, configuration parameters, existing tests or tolerances changed.

Full Sim throughput, seed 1, `decider="energy", chem_elements="real", chem_canonical="fast", n_elements=9`, formation thermodynamics, `max_agents=5000`. Each sample starts a fresh Sim, warms 20 ticks, then times 40 ticks with `perf_counter`, without cProfile. Three sequential samples per case, median reported; compilation/startup excluded.

| World / initial agents | Before ticks/s (three samples) | After ticks/s (three samples) | Median speedup |
| --- | --- | --- | --- |
| 24x24 / 300 | 23.44, 23.58, 23.62 → **23.58** | 89.81, 89.85, 86.79 → **89.81** | **3.81x** |
| 48x48 / 200 | 5.96, 5.84, 5.92 → **5.92** | 61.01, 61.32, 60.84 → **61.01** | **10.30x** |

The 48x48 result exceeds the 15 ticks/s target. These are warmed headless Sim measurements, not UI frame rates or long-run throughput claims.

cProfile, fresh 48x48/200 Sim, 20 warmup + 40 profiled ticks, cumulative seconds (rounded; small methods confirmed in a second profile):

| Function | Before | After |
| --- | ---: | ---: |
| Full `Sim.step` | 10.509 | 1.098 |
| `_step_formation` | 10.212 | 0.812 |
| `_diffuse_formation` | 2.858 | 0.020 |
| `_react_waste_formation` | 2.626 | 0.588 |
| `_biology_formation` | 0.750 | 0.018 |
| `_retry_overflow` | 0.434 | 0.050 |

Diffusion uses bounded NumPy buffers and a sequential Numba kernel. It preserves source-cell/slot/neighbor accumulation order, float64 transfers, sorted cid placement, float32 stores and overflow insertion order. Weathering, overflow retry/weathering and biology commit use sequential kernels without fastmath or parallel reductions. NumPy still performs the original four-slot weathering reductions and biology flux calculations. The constant atom-to-food reaction barrier is computed once per biology call. Weathering properties are cached only within the current step.

Reaction overflow is indexed once by cell, in dict insertion order, instead of scanning the entire store per cell. Repeated cells refresh their row. Candidate generation, RNG draws/permutations, reaction selection and commits remain sequential Python: they create chemistry objects, can intern compounds and consume shared work in order. Vectorizing these operations would risk changing RNG and chemistry state; the measured target is already met.

All mandatory fingerprints matched before and after:

| Gate | seed 1 | seed 2 | seed 3 |
| --- | --- | --- | --- |
| `energy_hash.py --ticks 100 --thermo formation --cfg chem_elements=real,chem_canonical=fast,n_elements=9` | `281851e38babde78` | `1872164f5df9e237` | `35c5c17ba6d6605e` |
| Default `energy_hash.py` (legacy, 200 ticks) | `434939632baa13b3` | `20730d4f33874240` | `dc20c557f783bbc0` |

`scripts/accept.py --level hash`: **match**, exit 0, before and after. Its main function was run via `runpy` with only `Path.write_text` for `reports/accept/*.json` suppressed, so the gate and existing reference were unchanged and no out-of-scope report was overwritten.

`pytest -q tests/test_ecology.py tests/test_pool_thermodynamics.py tests/test_world_pool.py tests/test_ledger.py tests/test_sim.py tests/test_ecology_formation_perf.py`: **91 passed in 39.26s** (71 existing + 20 new). A unique `--basetemp` inside this checkout's `.numba_cache` was required: default system Temp access produced four fixture setup PermissionErrors on the first run (87 passed); the complete rerun passed without test changes.

The new tests freeze five original scalar methods from the baseline commit. They compare raw array bytes, ordered overflow entries, hexadecimal energy totals, solar budgets and RNG state; cover reflecting boundaries, duplicate cids, subnormals, zero/full diffusion, exhausted/absent sunlight, full waste rows, overflow and repeated reaction cells. Three seeded full simulations are compared every tick for 40 ticks under mixed deposits and restricted sunlight.

Each throughput sample also matched a SHA-256 fingerprint of unsorted agent arrays, stock, biomass, waste cids/quantities, ordered overflow and energy totals after 60 ticks:

- 24x24: `9d6db2ec3f947ec98095b8f5c4066ce9e0c111c2cf2acc3978e074cafe684c5a`
- 48x48: `4dfd27bc4f423e2e1b98a39895d643df6eb2cf91d83c3323886fd1f05cbbe014`

The requested venv executable failed with `No Python at ...Python312...`. All runs used the authorized fallback `C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe` (Python 3.12.14), NumPy 2.5.4 and Numba 0.68.1, with `PYTHONIOENCODING=utf-8` and `PYTHONPATH=<cwd>;C:\Users\ninja\Desktop\Thermobox\venv\Lib\site-packages`. Kernels use the existing optional Numba wrapper and its checkout-local cache.

To reproduce the timing comparison, run the following through that Python with `-B -` from this checkout (the frozen scalar class needs no git access):

```python
import runpy, statistics, time
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
Scalar = runpy.run_path("tests/test_ecology_formation_perf.py")["_ScalarFormation"]
for size, agents in [(24, 300), (48, 200)]:
    for baseline in (True, False):
        samples = []
        for _ in range(3):
            sim = Sim(WorldConfig(seed=1, width=size, height=size,
                n_agents=agents, max_agents=5000, decider="energy",
                chem_elements="real", chem_canonical="fast", n_elements=9),
                thermodynamics="formation")
            if baseline:
                sim.eco.__class__ = Scalar
            for _ in range(20):
                sim.step()
            start = time.perf_counter()
            for _ in range(40):
                sim.step()
            samples.append(40 / (time.perf_counter() - start))
        print(size, agents, "before" if baseline else "after",
              samples, statistics.median(samples))
```

For profiling, use the same constructor/warmup, then wrap 40 `sim.step()` calls with `cProfile.Profile().enable()` / `.disable()` and inspect `pstats.Stats(profile).sort_stats("cumulative")`.
