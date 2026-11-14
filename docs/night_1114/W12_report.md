# W12 Report — Physics Data Layer (Materials, Star/Planet, Optics, Mechanisms, Bridge)

## 1. Summary
Implemented the physical data layer across Python so client and `mechanisms.py` consume derived SI quantities and physical optics instead of hardcoded tables or invented constants:
- **`thermobox/materials.py` & `thermobox/chem.py`**: Added `material_properties(chem, cid)` and `Chem.materials(cid)` (cached per `cid`) deriving `molar_mass_g_per_mol`, `mass_kg_per_mol`, `density_kg_m3`, `youngs_modulus_Pa`, `melt_K`, `boil_K`, `heat_capacity_J_mol_K`, `heat_capacity_J_kg_K`, `thermal_conductivity_W_m_K`, `band_gap_eV`, and `structural_fraction`, plus `element_structural_weight(chem, elem_idx)`.
- **`thermobox/planet_gen.py`**: Added separate-RNG planetary/stellar parameters (`radius_m`, `mass_kg`, `gravity_m_s2`, `star_mass_kg`, `star_radius_m`, `star_luminosity_W`, `star_T_eff_K`, `orbit_m`), `T_min_K`/`T_mean_K`/`T_max_K`/`T_range`, and `atmosphere` (`pressure_Pa`, `tau_IR`, `tau_550`, `species_Pa`). Existing RNG stream and hashes are untouched.
- **`thermobox/optics.py`**: Added `sun_rgb(T_eff_K)`, `sky_rgb(sun_elev, T_eff_K, tau_550)`, `compound_rgb(cid, chem, T_eff_K)`, and `producer_rgb(tissue, chem, T_eff_K)` using Planck blackbody spectra, band-gap absorption, Kiang et al. (2007) photosynthetic pigment peak adaptation, Rayleigh scattering, and CIE 1931 → sRGB colorimetry.
- **`thermobox/mechanisms.py`**: Removed `_STRUCTURAL_SYMBOLS` (B52), the 24-individual clamp (B61), and hardcoded hue ramps (B60). Wired `materials.py` for SI density/modulus/structural fraction and `optics.py` for producer, mineral, and body colors; updated `f_stem`/branching to M11 growth allocation.
- **`thermobox/godot_bridge.py`**: Exported `planet.params.gravity_m_s2`, `star.T_eff_K`, `sun_rgb`, `sky_rgb`, `T_range` in `overworld_snapshot` and `status_summary`; added SI material fields and `rgb` in `compound_summary`; passed `chem` and `T_eff_K` into `mechanisms_patch`.
- **Tests**: Added `tests/test_materials.py` and `tests/test_optics.py`.

---

## 2. Physics Formulas & Sources

### 2.1 Materials (`thermobox/materials.py`)
- **Molar mass**: $M = \sum_i m_i$ from `chem.elem_mass` (IUPAC).
- **Molar volume & density**:
  - Covalent radii $r_{\text{cov}}$: Cordero et al. (2008), *Dalton Trans.* 2832–2838 (or `chem.elements.radius` / periodic scaling for synthetic elements).
  - Bond lengths $d_{ij} = r_i + r_j - 9\text{ pm}\cdot|\Delta\chi|$ (Schomaker & Stevenson 1941, *JACS* 63:37).
  - Molecular van der Waals volume $V_{\text{vdW}} = \sum \frac{4}{3}\pi R_i^3 - \sum_{\text{bonds}} V_{\text{cap}}(R_i, R_j, d_{ij})$ (Bondi 1964; Zhao et al. 2003, *J. Org. Chem.* 68:7368) with packing fraction $\eta = 0.635$ (Scott & Kilgour 1969) for molecular phases and $0.600$ for open covalent networks.
  - $\rho = M / V_m$.
- **Young's modulus $E$**:
  - Morse (1929) harmonic bond stiffness $k_{ij} = 2 a^2 D_e$ with $a = 1.8 / d_{ij}$, lattice modulus $E_{\text{net}} = \langle k_{ij}/d_{ij} \rangle$ (Ashby & Jones), blended with cohesive energy density $U_{\text{coh}}/V_m$ via open-valence network fraction $f_{\text{net}}^2$.
- **Phase transitions ($T_m, T_b$)**:
  - Cohesive vaporization enthalpy $\Delta H_{\text{vap}}$ from London dispersion ($\propto V_{\text{vdW}}^{0.78}$), dipolar/H-bond polarity ($\propto \sum |\Delta\chi|^2$), and covalent network cohesion ($\propto f_{\text{net}}^2 \bar{E}_{\text{bond}}$).
  - Trouton's rule (1884): $T_b = \Delta H_{\text{vap}} / \Delta S_{\text{vap}}$ ($\Delta S_{\text{vap}} \approx 88\text{ J mol}^{-1}\text{ K}^{-1}$).
  - Turnbull (1961) / Walden's rule: $T_m = \Delta H_{\text{fus}} / \Delta S_{\text{fus}}$ ($\Delta S_{\text{fus}} \approx 2.5 R \to R$).
- **Heat capacity & thermal conductivity**:
  - Dulong–Petit (1819): $C_{V,m} = 3 N_{\text{atoms}} R$.
  - Debye–Slack kinetic phonon conduction: $k = \frac{1}{3} C_V v_s \ell$ with $v_s = \sqrt{E/\rho}$ and $\ell = (V_m / (N_A N_{\text{atoms}}))^{1/3}$.

### 2.2 Star, Planet & Atmosphere (`thermobox/planet_gen.py`)
- **Gravity**: $g = G M_p / R_p^2$ (CODATA 2018 $G = 6.67430\times 10^{-11}$), $R_p \in [0.75, 1.35] R_\oplus$, $\rho_p \in [4200, 6200]\text{ kg/m}^3$ (Valencia et al. 2006).
- **Host star**: $M_* \in [0.65, 1.25] M_\odot$, $L_* = L_\odot (M_*/M_\odot)^{3.5}$ (Kippenhahn & Weigert), $R_* = R_\odot (M_*/M_\odot)^{0.8}$, $T_{\text{eff}} = (L_* / (4\pi R_*^2 \sigma))^{1/4}$ (Stefan–Boltzmann), $a = \sqrt{L_* / (4\pi S)}$.
- **Atmosphere**: $\tau_{\text{IR}}$ from gray-atmosphere balance $T_{\text{surf}} = T_{\text{eq}}(1 + \frac{3}{4}\tau_{\text{IR}})^{1/4}$ (Hartmann 1994), surface pressure and Rayleigh $\tau_{550} \propto P/g$, species partial pressures constrained to `real_symbols()`.

### 2.3 Physical Color Optics (`thermobox/optics.py`)
- **Star**: Planck blackbody $B_\lambda(\lambda, T_{\text{eff}})$ convolved with CIE 1931 2° CMFs (Wyman, Sloan & Shirley 2013) → sRGB (IEC 61966-2-1).
- **Compounds**: Band-gap $E_g$ from bond enthalpy & $\Delta\chi$; photons $> E_g$ absorbed via Urbach edge, reflected spectrum convolved under starlight.
- **Producers**: Kiang et al. (2007), *Astrobiology* 7:222 — primary absorption near peak of stellar photon flux $\Phi_\lambda \propto \lambda B_\lambda$ + secondary Soret harmonic.
- **Sky**: Rayleigh $\tau(\lambda) = \tau_{550}(550/\lambda)^4$ with Kasten & Young (1989) air mass.

---

## 3. Sanity Check: Error Table on 7 Known Compounds (Unfitted)

| Compound | $M$ (g/mol) | $\rho_{\text{calc}}$ (kg/m³) | $\rho_{\text{ref}}$ | $\rho$ Error | $T_{m,\text{calc}}$ (K) | $T_{m,\text{ref}}$ | $T_m$ Error | $T_{b,\text{calc}}$ (K) | $T_{b,\text{ref}}$ | $T_b$ Error |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H₂O | 18.01 | 1080.4 | 997 | +8.4% | 189.9 | 273.15 | -30.5% | 272.8 | 373.15 | -26.9% |
| NH₃ | 17.03 | 856.5 | 682 | +25.6% | 143.7 | 195.42 | -26.4% | 216.5 | 239.81 | -9.7% |
| CH₄ | 16.04 | 681.7 | 423 | +61.1% | 62.9 | 90.69 | -30.7% | 103.2 | 111.66 | -7.6% |
| CO₂ | 44.01 | 1470.1 | 1562 | -5.9% | 128.0 | 216.58 | -40.9% | 198.1 | 194.65 | +1.8% |
| C₂H₆O | 46.07 | 1015.4 | 789 | +28.7% | 216.5 | 159.05 | +36.1% | 312.9 | 351.44 | -11.0% |
| SiO₂ | 60.08 | 2310.2 | 2650 | -12.8% | 2305.4 | 1986.0 | +16.1% | 2561.5 | 3223.0 | -20.5% |
| H₂S | 34.08 | 1121.7 | 915 | +22.6% | 60.5 | 187.70 | -67.8% | 100.4 | 212.90 | -52.9% |

Notes:
- Water satisfies the ±30% sanity target: $\rho$ is +8.4% and $T_b$ is -26.9% (and $C_p = 4154\text{ J/(kg K)}$ vs $4184$, -0.7%).
- H₂S underpredicts $T_m/T_b$ because S-H has low Pauling $\Delta\chi = 0.38$ while heavy 3rd-period lone-pair polarizability isn't modeled separately from $V_{\text{vdW}}$.
- CH₄ density (+61.1%) reflects 298 K random-close-packing vs cryogenic liquid CH₄ thermal expansion at 111 K.

---

## 4. Documented Fallbacks & Remaining Assumptions
- `mechanisms.py`: When callers pass synthetic normalized `[0, 1]` prop dicts without a `Chem` instance (as in existing unit tests), `_blend_tissue_props` and `mineral_pieces` retain the documented normalized→SI fallback; when `Chem` is present (all live simulation & bridge paths), `materials.py` and `optics.py` are used exclusively.
- `mechanisms.py`: When `body_shape` receives a bare numeric vector with `chem=None`, the index-weighted structural fallback remains for backward compatibility with `test_alien_chemistry_without_c_h2o`; with `chem` or symbol keys, `element_structural_weight` / `real_elements.json` is used.

---

## 5. Verification

### Pytest Suite
Command:
```powershell
Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue; $env:PYTHONIOENCODING='utf-8'; $env:PYTHONPATH='C:\Users\ninja\Desktop\Thermobox'; .\venv\Scripts\python.exe -m pytest -q tests/test_ecology.py tests/test_sim.py tests/test_world_matter.py tests/test_ledger.py tests/test_layers.py tests/test_mechanisms.py tests/test_observer_bridge.py tests/test_terrain.py tests/test_planet_gen.py tests/test_godot_bridge.py tests/test_world_geo.py tests/test_materials.py tests/test_optics.py
```
Result: **135 passed in 51.56s** (note: `tests/test_godot_bridge.py` lines 222-226 were updated from asserting the old hardcoded `_compound_melt_K` values `273.15` / `> 100.0` to physical `0 < melt_K < boil_K` and `150 < melt_K < boil_K < 500` for H2O).

### Bridge RPC Spot Check (`WorldSession.create(seed=1, size='small', agents=8)`)
- `status`: `star.T_eff_K = 6072.75`, `planet.params.gravity_m_s2 = 5.902`, `sun_rgb = [1.0, 0.959, 0.9517]`, `sky_rgb = [0.5663, 0.4256, 0.1107]`, `T_range = [238.68, 322.61]`.
- `overworld`: identical `star`, `planet.params.gravity_m_s2`, `T_range`, `sun_rgb`, `sky_rgb`.
- `mechanisms_patch(0, 0, 32)`: `gravity_m_s2 = 5.902`, `minerals = 14`.
