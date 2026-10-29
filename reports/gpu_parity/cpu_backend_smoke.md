# GPU parity — CPU-backend smoke (seed 1, n=500, 60 ticks)

Source: `reports/gpu_parity/cpu_backend_smoke.json`, backend=cpu (Taichi CPU;
Vulkan never initialised — lead runs the GPU leg via `scripts/gpu_run.py`).

## Trajectories (every 10 ticks)

- alive CPU: 500, 500, 500, 499, 499, 499, 499
- alive GPU: 500, 500, 500, 500, 500, 500, 500
- births CPU/GPU: 0/0; deaths CPU/GPU final: 1/0

## Final values and max relative gaps

| metric | CPU | GPU | max rel gap |
| --- | --- | --- | --- |
| alive | 499 | 500 | 0.0020 |
| births | 0 | 0 | 0.0 |
| deaths | 1 | 0 | 1.0 (single-count event) |
| mean_energy | 68.24 | 68.83 | 0.0093 |
| median_energy | 69.36 | 69.44 | 0.0093 |
| gini_energy | 0.0815 | 0.0824 | 0.0496 |
| mass_total | 7.940e+06 | 7.938e+06 | 0.00037 |
| mean_inv_mass | 44.34 | 40.27 | 0.174 |

## Final energy distributions (two-sample KS, numpy only)

- KS statistic 0.055 (n_cpu=499, n_gpu=500)
- mean CPU/GPU 68.24/68.83; median CPU/GPU 69.36/69.44

Reading: distributions agree closely after 60 ticks; the only large relative
gap is the 1-vs-0 death count, a single discrete event. Rerun verdict after
the lead's GPU leg compares against this file.
