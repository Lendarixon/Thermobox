"""Physical colour optics: Planck stellar spectra, band-gap reflection, Kiang (2007)
photosynthetic pigments, Rayleigh sky scattering, and CIE 1931 -> sRGB colorimetry.

Sources:
- Planck blackbody radiance: Planck (1901), CODATA 2018 h, c, k_B.
- CIE 1931 2-deg color matching functions: Wyman, Sloan & Shirley (2013),
  "Simple Analytic Approximations to the CIE XYZ Color Matching Functions",
  Journal of Computer Graphics Techniques (JCGT) 2(2), 1-11.
- sRGB transfer & XYZ->sRGB matrix: IEC 61966-2-1.
- Photosynthetic pigment peak adaptation to host-star photon flux:
  Kiang et al. (2007), "Spectral Signatures of Photosynthesis. I. Review of
  Earth Organisms" & II, Astrobiology 7(1), 222-274.
- Rayleigh scattering: Strutt / Rayleigh (1871), Phil. Mag. 41, 107 (tau ~ lambda^-4);
  Kasten & Young (1989) air mass formula, Appl. Opt. 28, 4735.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

import numpy as np

from .materials import material_properties

# CODATA 2018 constants
_H_PLANCK = 6.62607015e-34   # J s
_C_LIGHT = 2.99792458e8      # m / s
_K_BOLTZ = 1.380649e-23      # J / K
_HC_EV_NM = 1239.841984      # h*c / e in eV*nm

# Visible wavelength grid: 380..780 nm (step 10 nm, 41 samples)
_LAMBDA_NM = np.linspace(380.0, 780.0, 41, dtype=np.float64)
_LAMBDA_M = _LAMBDA_NM * 1e-9
_PHOTON_EV = _HC_EV_NM / _LAMBDA_NM

# IEC 61966-2-1 CIE XYZ (D65) -> linear sRGB matrix
_XYZ_TO_SRGB = np.array([
    [ 3.2404542, -1.5371385, -0.4985314],
    [-0.9692660,  1.8760108,  0.0415560],
    [ 0.0556434, -0.2040259,  1.0572252],
], dtype=np.float64)


def _cie_1931_xyz_cmf(lam_nm: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Analytic CIE 1931 2-deg color matching functions (Wyman, Sloan & Shirley 2013)."""
    t1 = (lam_nm - 442.0) * np.where(lam_nm < 442.0, 0.0624, 0.0374)
    t2 = (lam_nm - 599.8) * np.where(lam_nm < 599.8, 0.0264, 0.0323)
    t3 = (lam_nm - 501.1) * np.where(lam_nm < 501.1, 0.0490, 0.0382)
    x_bar = 0.362 * np.exp(-0.5 * t1 * t1) + 1.056 * np.exp(-0.5 * t2 * t2) - 0.065 * np.exp(-0.5 * t3 * t3)

    u1 = (lam_nm - 568.8) * np.where(lam_nm < 568.8, 0.0213, 0.0247)
    u2 = (lam_nm - 530.9) * np.where(lam_nm < 530.9, 0.0613, 0.0322)
    y_bar = 0.821 * np.exp(-0.5 * u1 * u1) + 0.286 * np.exp(-0.5 * u2 * u2)

    v1 = (lam_nm - 437.0) * np.where(lam_nm < 437.0, 0.0845, 0.0278)
    v2 = (lam_nm - 459.0) * np.where(lam_nm < 459.0, 0.0385, 0.0725)
    z_bar = 1.217 * np.exp(-0.5 * v1 * v1) + 0.681 * np.exp(-0.5 * v2 * v2)
    return x_bar, y_bar, z_bar


_X_BAR, _Y_BAR, _Z_BAR = _cie_1931_xyz_cmf(_LAMBDA_NM)


def planck_radiance(lambda_m: np.ndarray, T_eff_K: float) -> np.ndarray:
    """Planck spectral radiance B_lambda(lambda, T) in W / (m^2 sr m)."""
    T = max(200.0, float(T_eff_K))
    x = (_H_PLANCK * _C_LIGHT) / (lambda_m * _K_BOLTZ * T)
    x = np.clip(x, 1e-6, 700.0)
    return (2.0 * _H_PLANCK * (_C_LIGHT ** 2)) / ((lambda_m ** 5) * np.expm1(x))


def _srgb_gamma(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * (c ** (1.0 / 2.4)) - 0.055)


def _spectrum_to_srgb(
    spectrum: np.ndarray,
    ref_illuminant: np.ndarray | None = None,
    exposure: float = 1.0,
) -> list[float]:
    """Convolve spectral radiance with CIE 1931 CMFs and convert to sRGB [0, 1]^3."""
    X = float(np.trapezoid(spectrum * _X_BAR, _LAMBDA_NM))
    Y = float(np.trapezoid(spectrum * _Y_BAR, _LAMBDA_NM))
    Z = float(np.trapezoid(spectrum * _Z_BAR, _LAMBDA_NM))
    if ref_illuminant is not None:
        Y_ref = float(np.trapezoid(ref_illuminant * _Y_BAR, _LAMBDA_NM))
    else:
        Y_ref = Y
    norm = max(1e-30, Y_ref)
    xyz = np.array([X / norm, Y / norm, Z / norm], dtype=np.float64) * float(exposure)
    lin = _XYZ_TO_SRGB @ xyz
    # Preserve chromaticity on gamut overflow by scaling down if max > 1
    lin = np.maximum(0.0, lin)
    mx = float(np.max(lin))
    if mx > 1.0:
        lin = lin / mx
    srgb = _srgb_gamma(lin)
    return [round(float(srgb[0]), 4), round(float(srgb[1]), 4), round(float(srgb[2]), 4)]


def sun_rgb(T_eff_K: float = 5772.0) -> list[float]:
    """Apparent sRGB color of a star with effective temperature `T_eff_K` (Planck blackbody)."""
    b = planck_radiance(_LAMBDA_M, T_eff_K)
    return _spectrum_to_srgb(b, ref_illuminant=None, exposure=1.0)


def sky_rgb(
    sun_elev: float = 45.0,
    T_eff_K: float = 5772.0,
    tau_550: float = 0.097,
) -> list[float]:
    """Rayleigh-scattered sky sRGB color at solar elevation `sun_elev` (degrees, 0..90).

    Uses Rayleigh lambda^-4 optical depth and Kasten-Young (1989) air mass.
    """
    elev_deg = max(0.0, min(90.0, float(sun_elev)))
    elev_rad = math.radians(elev_deg)
    # Kasten & Young (1989) air mass
    m_air = 1.0 / (math.sin(elev_rad) + 0.50572 * ((elev_deg + 6.07995) ** -1.6364))
    m_air = min(38.0, max(1.0, m_air))

    tau_ray = max(0.005, float(tau_550)) * ((550.0 / _LAMBDA_NM) ** 4)
    star_spec = planck_radiance(_LAMBDA_M, T_eff_K)
    # Single-scattering sky radiance: scattered fraction (1 - exp(-tau)) * transmitted beam exp(-tau * m)
    # Normalized relative to zenith sun-lit sky brightness
    scat = star_spec * (1.0 - np.exp(-tau_ray)) * np.exp(-0.5 * tau_ray * m_air)
    # Scale exposure by zenith Rayleigh reference so noon Earth sky has realistic luminance
    zenith_ref = star_spec * (1.0 - np.exp(-0.097 * ((550.0 / _LAMBDA_NM) ** 4)))
    return _spectrum_to_srgb(scat, ref_illuminant=zenith_ref, exposure=0.85)


def _resolve_band_gap_eV(chem: Any, cid: int) -> float:
    if chem is None:
        return 2.6
    mat = material_properties(chem, int(cid))
    return float(mat["band_gap_eV"])


def compound_rgb(
    cid: Any,
    chem: Any = None,
    T_eff_K: float = 5772.0,
    *,
    band_gap_eV: float | None = None,
) -> list[float]:
    """Compute physical sRGB of compound `cid` via band-gap absorption under starlight `T_eff_K`.

    Photons with energy > E_g are absorbed (smooth Urbach edge); lower-energy photons reflect.
    Also accepts `(chem, cid)` positional order if `cid` is a Chem instance.
    """
    if chem is not None and not isinstance(cid, (int, np.integer)) and isinstance(chem, (int, np.integer)):
        chem, cid = cid, int(chem)
    e_g = float(band_gap_eV) if band_gap_eV is not None else _resolve_band_gap_eV(chem, int(cid))

    # Urbach tail width ~ 0.22 eV; diffuse surface base reflectance ~ 0.12
    urbach_eV = 0.22
    trans = 1.0 / (1.0 + np.exp(np.clip((_PHOTON_EV - e_g) / urbach_eV, -40.0, 40.0)))
    # Wide-gap dielectrics (E_g > 3.5 eV) have weak bulk scattering + slight Rayleigh blue tint
    if e_g > 3.5:
        reflectance = 0.14 + 0.55 * trans * (0.75 + 0.25 * ((450.0 / _LAMBDA_NM) ** 2))
    else:
        reflectance = 0.10 + 0.78 * trans

    star_spec = planck_radiance(_LAMBDA_M, T_eff_K)
    reflected = star_spec * np.clip(reflectance, 0.0, 1.0)
    return _spectrum_to_srgb(reflected, ref_illuminant=star_spec, exposure=1.0)


def producer_rgb(
    tissue: Mapping[Any, float] | Any,
    chem: Any = None,
    T_eff_K: float = 5772.0,
    *,
    props: Any = None,
) -> list[float]:
    """Compute photosynthetic producer sRGB under star `T_eff_K` (Kiang et al. 2007).

    Pigments absorb near the peak of the host star's photon flux Phi_lambda ~ lambda * B_lambda
    (plus a secondary shorter-wavelength Soret-like band), reflecting the remaining spectrum.
    """
    if chem is not None and not isinstance(tissue, Mapping) and isinstance(chem, Mapping):
        chem, tissue = tissue, chem

    # Find stellar photon flux peak over 350..1100 nm
    lam_wide_nm = np.linspace(350.0, 1100.0, 151, dtype=np.float64)
    b_wide = planck_radiance(lam_wide_nm * 1e-9, T_eff_K)
    phi_wide = lam_wide_nm * b_wide
    lam_peak_nm = float(lam_wide_nm[int(np.argmax(phi_wide))])

    # Primary absorption band near photon-flux peak (clamped to PAR upper bound ~720 nm for pigment)
    # and secondary Soret harmonic at ~0.65 * lam_1
    lam_1 = min(720.0, max(440.0, lam_peak_nm))
    lam_2 = max(390.0, 0.65 * lam_1)

    # Tissue modulation from compound band gaps / energy_yield if available
    shift_nm = 0.0
    if isinstance(tissue, Mapping) and chem is not None:
        tot = 0.0
        eg_avg = 0.0
        for cid, frac in tissue.items():
            f = float(frac)
            if f > 0.0:
                try:
                    eg_avg += f * _resolve_band_gap_eV(chem, int(cid))
                    tot += f
                except Exception:
                    pass
        if tot > 0.0:
            eg_avg /= tot
            shift_nm = max(-35.0, min(35.0, (2.5 - eg_avg) * 18.0))

    abs_1 = 0.82 * np.exp(-0.5 * ((_LAMBDA_NM - (lam_1 + shift_nm)) / 42.0) ** 2)
    abs_2 = 0.72 * np.exp(-0.5 * ((_LAMBDA_NM - (lam_2 + 0.5 * shift_nm)) / 32.0) ** 2)
    absorb = np.clip(abs_1 + abs_2, 0.0, 0.94)
    reflectance = 0.08 + 0.72 * (1.0 - absorb)

    star_spec = planck_radiance(_LAMBDA_M, T_eff_K)
    reflected = star_spec * reflectance
    return _spectrum_to_srgb(reflected, ref_illuminant=star_spec, exposure=1.0)
