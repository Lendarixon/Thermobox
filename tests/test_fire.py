"""Tests for thermobox.fire hot-parcel lightning ignition."""

import math
import pytest

from thermobox.fire import (
    H_PLANCK,
    K_BOLTZMANN,
    R_GAS,
    cp_from_atoms,
    eyring_rate,
    parcel_ignition,
)


def test_cp_from_atoms_dulong_petit():
    assert cp_from_atoms(1) == pytest.approx(3.0 * R_GAS)
    assert cp_from_atoms(9) == pytest.approx(27.0 * R_GAS)
    with pytest.raises(ValueError):
        cp_from_atoms(0)
    with pytest.raises(ValueError):
        cp_from_atoms(-2)


def test_eyring_rate_codata_formula():
    T = 1000.0
    Ea = 43057.0 * R_GAS
    expected = (K_BOLTZMANN * T / H_PLANCK) * math.exp(-Ea / (R_GAS * T))
    assert eyring_rate(T, Ea) == pytest.approx(expected, rel=1e-12)
    assert eyring_rate(T, 0.0) == pytest.approx(K_BOLTZMANN * T / H_PLANCK, rel=1e-12)


def test_energy_conserved():
    cp = cp_from_atoms(9)
    E_flash = 1e9
    T_air = 285.0
    res = parcel_ignition(
        E_flash_J=E_flash,
        fuel_mol_cell=1e6,
        T_air_K=T_air,
        Ea_J_mol=43057.0 * R_GAS,
        dH_J_mol=-1e6,
        cp_fuel_J_molK=cp,
        dt_s=3600.0,
    )
    heating_J = cp * (res["T_p_K"] - T_air) * res["n_p_mol"]
    assert heating_J <= E_flash * (1.0 + 1e-12)
    assert res["n_p_mol"] <= 1e6
    assert res["burned_mol"] >= 1.0
    assert res["burned_mol"] <= res["n_p_mol"]


def test_huge_ea_burns_nothing():
    cp = cp_from_atoms(9)
    res = parcel_ignition(
        E_flash_J=1e9,
        fuel_mol_cell=1e6,
        T_air_K=285.0,
        Ea_J_mol=1e12,
        dH_J_mol=-1e6,
        cp_fuel_J_molK=cp,
        dt_s=3600.0,
    )
    assert res["burned_mol"] == 0.0
    assert res["heat_J"] == 0.0
    assert res["self_sustaining"] is False


def test_no_fuel_burns_nothing():
    cp = cp_from_atoms(9)
    res = parcel_ignition(
        E_flash_J=1e9,
        fuel_mol_cell=0.0,
        T_air_K=285.0,
        Ea_J_mol=43057.0 * R_GAS,
        dH_J_mol=-1e6,
        cp_fuel_J_molK=cp,
        dt_s=3600.0,
    )
    assert res["burned_mol"] == 0.0
    assert res["heat_J"] == 0.0
    assert res["n_p_mol"] == 0.0
    assert res["self_sustaining"] is False


def test_no_flash_energy_burns_nothing():
    cp = cp_from_atoms(9)
    res = parcel_ignition(
        E_flash_J=0.0,
        fuel_mol_cell=1e6,
        T_air_K=285.0,
        Ea_J_mol=43057.0 * R_GAS,
        dH_J_mol=-1e6,
        cp_fuel_J_molK=cp,
        dt_s=3600.0,
    )
    assert res["burned_mol"] == 0.0
    assert res["heat_J"] == 0.0
    assert res["self_sustaining"] is False


def test_scarce_fuel_heats_all():
    cp = cp_from_atoms(9)
    fuel = 10.0
    E_flash = 1e9
    T_air = 285.0
    res = parcel_ignition(
        E_flash_J=E_flash,
        fuel_mol_cell=fuel,
        T_air_K=T_air,
        Ea_J_mol=43057.0 * R_GAS,
        dH_J_mol=-1e6,
        cp_fuel_J_molK=cp,
        dt_s=3600.0,
    )
    assert res["n_p_mol"] == pytest.approx(fuel)
    assert res["T_p_K"] == pytest.approx(T_air + E_flash / (cp * fuel))
    assert res["burned_mol"] == pytest.approx(fuel)


def test_monotonicity_in_flash_energy():
    cp = cp_from_atoms(9)
    energies = [1e3, 1e5, 1e7, 1e9, 1e11, 1e13]
    burned = [
        parcel_ignition(
            E_flash_J=e,
            fuel_mol_cell=1e6,
            T_air_K=285.0,
            Ea_J_mol=43057.0 * R_GAS,
            dH_J_mol=-1e6,
            cp_fuel_J_molK=cp,
            dt_s=3600.0,
        )["burned_mol"]
        for e in energies
    ]
    for a, b in zip(burned, burned[1:]):
        assert b >= a - 1e-12


def test_self_sustaining_flag():
    cp = cp_from_atoms(9)
    # Benchmark: 1 mol burned releases 1e6 J < 1e9 J flash energy -> False
    res_false = parcel_ignition(
        E_flash_J=1e9,
        fuel_mol_cell=1e6,
        T_air_K=285.0,
        Ea_J_mol=43057.0 * R_GAS,
        dH_J_mol=-1e6,
        cp_fuel_J_molK=cp,
        dt_s=3600.0,
    )
    assert res_false["self_sustaining"] is False

    # Highly exothermic reaction or high fuel consumption where heat >= E_flash
    res_true = parcel_ignition(
        E_flash_J=1e6,
        fuel_mol_cell=1e6,
        T_air_K=285.0,
        Ea_J_mol=43057.0 * R_GAS,
        dH_J_mol=-2e6,
        cp_fuel_J_molK=cp,
        dt_s=3600.0,
    )
    assert res_true["self_sustaining"] is True


def test_determinism():
    cp = cp_from_atoms(9)
    kwargs = dict(
        E_flash_J=1e9,
        fuel_mol_cell=1e6,
        T_air_K=285.0,
        Ea_J_mol=43057.0 * R_GAS,
        dH_J_mol=-1e6,
        cp_fuel_J_molK=cp,
        dt_s=3600.0,
    )
    assert parcel_ignition(**kwargs) == parcel_ignition(**kwargs)
