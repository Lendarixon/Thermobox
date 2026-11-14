"""Tests for thermobox.optics physical color derivations."""
from __future__ import annotations

from thermobox.chem import Chem
from thermobox.optics import compound_rgb, producer_rgb, sky_rgb, sun_rgb


def test_sun_rgb_temperature_shift():
    cool = sun_rgb(3200.0)
    solar = sun_rgb(5772.0)
    hot = sun_rgb(7500.0)
    for rgb in (cool, solar, hot):
        assert len(rgb) == 3
        assert all(0.0 <= ch <= 1.0 for ch in rgb)
    # Cool M-dwarf is red-dominated (R > B); hot F-star has much higher B/R ratio
    assert cool[0] > cool[2]
    assert (hot[2] / max(1e-6, hot[0])) > (cool[2] / max(1e-6, cool[0]))


def test_sky_rgb_rayleigh_and_elevation():
    zenith = sky_rgb(80.0, T_eff_K=5772.0, tau_550=0.097)
    horizon = sky_rgb(5.0, T_eff_K=5772.0, tau_550=0.097)
    # Zenith Rayleigh sky under G2V star is blue-dominated (B > R)
    assert zenith[2] > zenith[0]
    # Horizon has lower blue/red ratio due to greater air mass attenuation
    assert (horizon[2] / max(1e-6, horizon[0])) < (zenith[2] / max(1e-6, zenith[0]))


def test_producer_rgb_adapts_to_host_star():
    chem = Chem(seed=1, n_elements=9, elements="real")
    idx = {s: i for i, s in enumerate(chem.element_symbols)}
    food = chem.intern((idx["C"], idx["O"], idx["H"], idx["H"]), ((0, 1, 2), (0, 2, 1), (0, 3, 1)))
    g_star = producer_rgb({food: 1.0}, chem=chem, T_eff_K=5772.0)
    m_star = producer_rgb({food: 1.0}, chem=chem, T_eff_K=3400.0)
    f_star = producer_rgb({food: 1.0}, chem=chem, T_eff_K=7200.0)
    for rgb in (g_star, m_star, f_star):
        assert len(rgb) == 3
        assert all(0.0 <= ch <= 1.0 for ch in rgb)
    # Different host stars yield distinct photosynthetic pigment colors (Kiang et al. 2007)
    assert g_star != m_star
    assert g_star != f_star


def test_compound_rgb_band_gap_ordering():
    chem = Chem(seed=1, n_elements=9, elements="real")
    idx = {s: i for i, s in enumerate(chem.element_symbols)}
    s_cid = idx["S"]
    h2o_cid = chem.intern((idx["O"], idx["H"], idx["H"]), ((0, 1, 1), (0, 2, 1)))
    s_rgb = compound_rgb(s_cid, chem=chem, T_eff_K=5772.0)
    w_rgb = compound_rgb(h2o_cid, chem=chem, T_eff_K=5772.0)
    assert all(0.0 <= ch <= 1.0 for ch in s_rgb + w_rgb)
    # Wide-gap H2O has higher blue reflectance relative to red than narrow-gap S
    assert (w_rgb[2] / max(1e-6, w_rgb[0])) > (s_rgb[2] / max(1e-6, s_rgb[0]))
