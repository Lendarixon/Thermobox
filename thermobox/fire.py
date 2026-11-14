"""Hot-parcel lightning ignition physics (Eyring kinetics, Dulong-Petit cp).

Pure functions with no world/state dependencies, designed for integration into
``thermobox.climate.ignite_and_burn``.

Physical constants (CODATA 2018 exact SI definitions):
- R_GAS = 8.314462618 J/(mol*K)
- K_BOLTZMANN = 1.380649e-23 J/K
- H_PLANCK = 6.62607015e-34 J*s
"""

from __future__ import annotations

import math

R_GAS: float = 8.314462618          # J/(mol*K), CODATA 2018 exact
K_BOLTZMANN: float = 1.380649e-23   # J/K, CODATA 2018 exact
H_PLANCK: float = 6.62607015e-34    # J*s, CODATA 2018 exact


def cp_from_atoms(n_atoms_per_molecule: float) -> float:
    """Molar heat capacity c_p = 3 * R * n_atoms in J/(mol*K).

    Dulong-Petit law (Petit & Dulong 1819, Ann. Chim. Phys. 10:395):
    3 R per mole of atoms.
    """
    n = float(n_atoms_per_molecule)
    if n <= 0.0:
        raise ValueError("n_atoms_per_molecule must be positive")
    return 3.0 * R_GAS * n


def eyring_rate(T_K: float, Ea_J_mol: float) -> float:
    """Transition-state rate constant k(T) = (k_B * T / h) * exp(-Ea / (R * T)) in s^-1.

    Eyring equation (Eyring 1935, J. Chem. Phys. 3:107) using CODATA constants.
    Non-positive Ea is barrierless: k(T) = k_B * T / h.
    """
    t = max(float(T_K), 1.0)
    attempt = (K_BOLTZMANN * t) / H_PLANCK
    ea = float(Ea_J_mol)
    if ea <= 0.0:
        return attempt
    exponent = ea / (R_GAS * t)
    if exponent > 709.0:
        return 0.0
    return attempt * math.exp(-exponent)


def _no_ignition(T_air_K: float) -> dict[str, float | bool]:
    return {
        "T_p_K": float(T_air_K),
        "n_p_mol": 0.0,
        "burned_mol": 0.0,
        "heat_J": 0.0,
        "self_sustaining": False,
    }


def parcel_ignition(
    E_flash_J: float,
    fuel_mol_cell: float,
    T_air_K: float,
    Ea_J_mol: float,
    dH_J_mol: float,
    cp_fuel_J_molK: float,
    dt_s: float,
) -> dict[str, float | bool]:
    """Compute hot-parcel ignition by a lightning flash.

    The flash energy ``E_flash_J`` heats a fuel parcel of size ``n_p_mol``
    (capped at ``fuel_mol_cell``) from ``T_air_K`` to ``T_p_K`` such that
    ``n_p = E_flash / (cp * (T_p - T_air))`` and the Eyring rate burns at
    least 1 mol of the parcel over ``dt_s``: ``n_p * k(T_p) * dt_s >= 1``.

    Returns a dict with keys:
    - ``T_p_K``: parcel temperature (K)
    - ``n_p_mol``: heated parcel amount (mol)
    - ``burned_mol``: fuel burned in ``dt_s`` (mol)
    - ``heat_J``: combustion heat released (J)
    - ``self_sustaining``: True if ``heat_J >= cp * (T_p - T_air) * n_p``
    """
    e_flash = float(E_flash_J)
    fuel = float(fuel_mol_cell)
    t_air = float(T_air_K)
    ea = float(Ea_J_mol)
    dh = float(dH_J_mol)
    cp = float(cp_fuel_J_molK)
    dt = float(dt_s)

    if e_flash <= 0.0 or fuel <= 0.0 or cp <= 0.0 or dt <= 0.0 or t_air <= 0.0:
        return _no_ignition(t_air)

    # Temperature if all available fuel in the cell absorbs the flash energy.
    t_all = t_air + e_flash / (cp * fuel)
    rate_all = fuel * eyring_rate(t_all, ea) * dt

    if rate_all >= 1.0:
        t_p = t_all
        n_p = fuel
        burned = min(n_p, rate_all)
    else:
        # Need a smaller parcel (1.0 <= n_p < fuel) at higher T_p.
        # Upper temperature bound is heating 1.0 mol with the full flash energy;
        # a parcel smaller than 1.0 mol cannot burn >= 1.0 mol.
        if fuel < 1.0:
            return _no_ignition(t_air)

        t_1mol = t_air + e_flash / cp
        if t_1mol <= t_all:
            return _no_ignition(t_air)

        if eyring_rate(t_1mol, ea) * dt < 1.0:
            return _no_ignition(t_air)

        lo = t_all
        hi = t_1mol
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            if mid == lo or mid == hi:
                break
            n_mid = e_flash / (cp * (mid - t_air))
            if n_mid * eyring_rate(mid, ea) * dt >= 1.0:
                hi = mid
            else:
                lo = mid

        t_p = hi
        n_p = min(fuel, e_flash / (cp * (t_p - t_air)))
        burned = min(n_p, n_p * eyring_rate(t_p, ea) * dt)

    heat = -dh * burned
    heating_cost = cp * (t_p - t_air) * n_p
    self_sustaining = bool(heat >= heating_cost and burned > 0.0)

    return {
        "T_p_K": float(t_p),
        "n_p_mol": float(n_p),
        "burned_mol": float(burned),
        "heat_J": float(heat),
        "self_sustaining": self_sustaining,
    }
