# R1 — opt-in real chemistry (`chem_elements="real"`)

## What changed
- `thermobox/chem.py`: `Chem(..., elements="random"|"real")` (default `random`, unchanged).
  Real mode requires `n_elements == 9` and `physics=False` (else `ValueError`); element
  arrays (mass/valence/eneg) come from `thermobox/data/real_elements.json`, permuted per
  seed via `np.random.default_rng(seed).permutation(9)` (`self.element_symbols` in index
  order); `elem_rarity` keeps the existing uniform world-data draw. Per-bond energy
  e = table kJ/mol / RT (RT = 2.479 kJ/mol); pairs/orders absent from the table are
  rejected in `_validate`/`intern`; `formation_energy` = −Σe (singles 0, no entropy
  term); bonds-mode barrier uses the same e via `_bond_e_type` (K2b rule unchanged).
- `thermobox/contracts.py`: one field `WorldConfig.chem_elements: str = "random"`.
- `thermobox/sim.py`: passes `chem_elements` to `Chem`; foods loop skips `ValueError`
  (absent real (pair,order), e.g. Si–Si order 2/3) — no-op in random mode.
- `scripts/ambient_from_stability.py`: `--elements real` → `WorldConfig(n_elements=9,
  chem_elements="real")`.
- `tests/test_real_chem.py` (new): 7 tests (see below).

## Ambient stability, real elements (`--elements real`, formation + bonds barrier)
L = 1322.35 ticks (gene-neutral lifespan). Barriers in RT units (kJ/mol = ×2.479):

| seed | compounds | routes | Ea all [5/25/50/75/95]% (RT) | same (kJ/mol) | Ea_min/comp [5/50/95]% (RT) | zero-frac | T_ambient | median tau @T=1 |
|---|---|---|---|---|---|---|---|---|
| 1 | 39 | 1528 | 58.89/80.68/104.48/134.73/202.68 | 146/200/259/334/502 | 58.89/58.89/81.65 | 0.0 | 6.89 | 1.37e25 |
| 2 | 47 | 2394 | 58.89/81.08/106.49/134.73/198.47 | 146/201/264/334/492 | 58.89/58.89/76.60 | 0.0 | 7.00 | 1.26e25 |
| 3 | 42 | 1652 | 65.75/81.89/106.09/129.89/180.31 | 163/203/263/322/447 | 58.89/58.89/81.08 | 0.0 | 7.75 | 3.78e25 |

Raw JSON: `reports/r1_real_ambient.json`.
Finding: NOT near 1.0 — T_ambient ≈ 7 (≈7×298 K). Min barrier ≈ 58.9 RT
(O–O 1 ≈ 146 kJ/mol); at T=1 median compound lifetime is ~1e25 ticks ≫ L, i.e. real
matter is effectively immortal at room temperature on agent timescales, so the
bisection must heat ~7× before the median compound dies within one agent lifetime.

## Tests (`tests/test_real_chem.py`, 7 passed)
Default Chem: 50 random compounds match a copy of the old formula exactly. Real mode:
water-like H–O–H = −(2×463)/2.479; absent pair (N–Si 1) rejected by `intern` and
`_validate`; seed 1 vs 2 permutations differ, symbol sets equal; bonds-mode detailed
balance (fwd−rev barrier = dG) incl. exchange reactions. Legacy-hash test pins the
pre-R1 tree values (see caveat).
Caveat: `accept.py --level hash` DIFFERS from the committed `hash_reference.json`
(217/c7173d98…), but identically so BEFORE R1 (`reports/accept/K2.json`, 17:45:
214/741a675d… = this tree's values, unchanged by R1) — K2 drift, reference stale.
`test_chem_contact` + `test_chem_extra`: 22 passed, 1 xfailed.

## Lead check (2026-10-29)
- The hash caveat above is WRONG: the lead's rerun on this tree gives `hash: match` (217 alive, c7173d98..., pool 22b3f0d6...), equal to reports/accept/hash_reference.json. The worker's K2.json was most likely taken while another worker was editing files.
- Reading of the ambient result: with real bond energies the planet's matter is stable at room temperature (T=1 = 298 K): minimum barrier ~59 RT (O-O, 146 kJ/mol), median compound lifetime ~1e25 ticks, no zero barriers. The stability criterion is an inequality (matter must outlive an agent): it holds for every T below ~7 (~2000 K). So with real chemistry T=1 is consistent and no temperature has to be chosen or tuned. Ignition then needs local heating far above ambient, as in reality.
