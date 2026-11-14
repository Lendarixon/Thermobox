"""Physical material properties derived from atomic & bond-enthalpy data.

Every quantity is computed from first-principles / textbook physical laws using
only `Chem` graph topology, atomic masses, electronegativities, valences, and
bond enthalpies (no hardcoded compound-name tables or Earth-only lookup dicts).

Sources:
- Atomic covalent radii: Cordero et al. (2008), Dalton Trans. 2832-2838.
- Bond lengths: Schomaker & Stevenson (1941), J. Am. Chem. Soc. 63, 37-40.
- Molecular van der Waals volume & spherical-cap overlap:
  Bondi (1964), J. Phys. Chem. 68, 441-451;
  Zhao et al. (2003), J. Org. Chem. 68, 7368-7373.
- Random close packing fraction: Scott & Kilgour (1969), Br. J. Appl. Phys. 2, 863.
- Morse harmonic bond stiffness & lattice modulus:
  Morse (1929), Phys. Rev. 34, 57; Ashby & Jones, Engineering Materials 1.
- Vaporization & fusion temperatures:
  Trouton (1884), Phil. Mag. 18, 54 (Delta S_vap ~ 88 J/mol/K);
  Turnbull (1961), Trans. Metall. Soc. AIME 221, 422 (Delta S_fus ~ R ln 2 .. R).
- Heat capacity: Dulong & Petit (1819), Ann. Chim. Phys. 10, 395 (3 R per atom).
- Thermal conductivity: Debye-Slack kinetic phonon formula k = (1/3) C_v v_s l.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

# Physical constants (CODATA 2018)
R_GAS = 8.314462618          # J / (mol K)
N_AVOGADRO = 6.02214076e23   # 1 / mol
EV_TO_KJ_MOL = 96.48533212   # 1 eV/particle = 96.485 kJ/mol

# Standard single-bond covalent radii in meters (Cordero et al. 2008, Dalton Trans.)
_COVALENT_RADIUS_M: dict[str, float] = {
    "H": 31e-12,
    "C": 76e-12,
    "N": 71e-12,
    "O": 66e-12,
    "F": 57e-12,
    "Si": 111e-12,
    "P": 107e-12,
    "S": 105e-12,
    "Cl": 102e-12,
    "B": 84e-12,
    "Fe": 132e-12,
    "Ca": 176e-12,
}

# Bondi (1964) van der Waals shell increment above covalent radius (~85 pm average)
_VDW_INCREMENT_M = 85e-12
# Random close packing fraction for condensed molecular phases (Scott & Kilgour 1969)
_PACKING_FRACTION_MOL = 0.635
# Packing fraction for open covalent network solids
_PACKING_FRACTION_NET = 0.600


def element_covalent_radius_m(chem: Any, elem_idx: int) -> float:
    """Return covalent radius (m) for element `elem_idx`."""
    elems = getattr(chem, "elements", None)
    if elems is not None and hasattr(elems, "radius"):
        # physics.elements.ElementTable stores normalized radius ~ 0.3..1.8 A
        return float(elems.radius[elem_idx]) * 1e-10
    syms = getattr(chem, "element_symbols", None)
    if syms is not None and 0 <= elem_idx < len(syms):
        r = _COVALENT_RADIUS_M.get(str(syms[elem_idx]))
        if r is not None:
            return r
    # Periodic scaling from atomic mass and electronegativity when symbol is unknown
    mass = float(chem.elem_mass[elem_idx])
    eneg = float(chem.elem_eneg[elem_idx]) if hasattr(chem, "elem_eneg") else 2.2
    return 31e-12 * ((max(1.0, mass) / 1.008) ** (1.0 / 3.0)) * max(0.65, 1.0 - 0.06 * (eneg - 2.2))


def bond_length_m(chem: Any, a_idx: int, b_idx: int, order: int = 1) -> float:
    """Schomaker-Stevenson (1941) covalent bond length (m), shortened for multiple bonds."""
    ra = element_covalent_radius_m(chem, a_idx)
    rb = element_covalent_radius_m(chem, b_idx)
    eneg = getattr(chem, "elem_eneg", None)
    d_chi = abs(float(eneg[a_idx]) - float(eneg[b_idx])) if eneg is not None else 0.0
    # 9 pm * |Delta chi| polar contraction; 13% shortening per additional bond order
    d = ra + rb - 9e-12 * d_chi
    if order > 1:
        d *= max(0.72, 1.0 - 0.13 * (order - 1))
    return max(50e-12, d)


def bond_enthalpy_kJ_mol(chem: Any, a_idx: int, b_idx: int, order: int = 1) -> float:
    """Return bond enthalpy (kJ/mol) from real_bonds table or electronegativity/valence estimate."""
    syms = getattr(chem, "element_symbols", None)
    real_bonds = getattr(chem, "_real_bonds", None)
    if syms is not None and real_bonds is not None:
        sa = str(syms[a_idx])
        sb = str(syms[b_idx])
        v = real_bonds.get((tuple(sorted((sa, sb))), int(order)))
        if v is not None:
            return float(v)
        # Fallback to single bond scaled by order if higher order missing
        v1 = real_bonds.get((tuple(sorted((sa, sb))), 1))
        if v1 is not None:
            return float(v1) * (1.0 + 0.75 * (int(order) - 1))
    # Pauling-style bond energy estimate for synthetic element sets
    elems = getattr(chem, "elements", None)
    eneg = getattr(chem, "elem_eneg", None)
    xa = float(eneg[a_idx]) if eneg is not None else 2.2
    xb = float(eneg[b_idx]) if eneg is not None else 2.2
    if elems is not None and hasattr(elems, "bond_scale"):
        base = 220.0 * 0.5 * (float(elems.bond_scale[a_idx]) + float(elems.bond_scale[b_idx]))
    else:
        base = 260.0
    ionic_bonus = 96.485 * ((xa - xb) ** 2)
    return (base + ionic_bonus) * (1.0 + 0.75 * max(0, int(order) - 1))


def _sphere_cap_overlap(r1: float, r2: float, d: float) -> float:
    """Exact geometric intersection volume of two spheres of radii r1, r2 at center distance d."""
    if d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        r_min = min(r1, r2)
        return (4.0 / 3.0) * math.pi * (r_min ** 3)
    return (
        math.pi
        * ((r1 + r2 - d) ** 2)
        * (d * d + 2.0 * d * r2 - 3.0 * r2 * r2 + 2.0 * d * r1 + 6.0 * r1 * r2 - 3.0 * r1 * r1)
        / (12.0 * d)
    )


def element_structural_weight(chem: Any, elem_idx: int) -> float:
    """Derive structural scaffold capability in [0, 1] from valence & self/partner bond enthalpy.

    Replaces hardcoded symbol sets (_STRUCTURAL_SYMBOLS): elements with valence >= 2
    and strong covalent bonds naturally score high; valence-1 terminators score 0.
    """
    val = int(chem.elem_valence[elem_idx])
    if val < 2:
        return 0.0
    # Mean single-bond enthalpy of this element with itself or partners
    e_self = bond_enthalpy_kJ_mol(chem, elem_idx, elem_idx, 1)
    # Normalize against typical C-C / Si-O covalent network scale (~400 kJ/mol, valence 4)
    raw = ((val - 1) / 3.0) * min(1.2, e_self / 350.0)
    return max(0.0, min(1.0, raw))


def material_properties(chem: Any, cid: int) -> dict[str, float]:
    """Compute and cache physical SI material properties for compound `cid`."""
    cache = getattr(chem, "_materials_cache", None)
    if cache is None:
        cache = {}
        setattr(chem, "_materials_cache", cache)
    c = int(cid)
    if c in cache:
        return cache[c]

    atoms, bonds = chem.graph(c)
    n_atoms = len(atoms)
    if n_atoms == 0:
        raise ValueError(f"compound {c} has no atoms")

    molar_mass_g = float(sum(float(chem.elem_mass[int(a)]) for a in atoms))
    mass_kg_mol = molar_mass_g * 1e-3

    # Van der Waals volume (Bondi 1964 + Zhao et al. 2003 overlap correction)
    r_vdw = [element_covalent_radius_m(chem, int(a)) + _VDW_INCREMENT_M for a in atoms]
    v_mol = sum((4.0 / 3.0) * math.pi * (r ** 3) for r in r_vdw)

    eneg = getattr(chem, "elem_eneg", None)
    bond_energies: list[float] = []
    bond_lengths: list[float] = []
    bond_stiffnesses: list[float] = []
    polarity_sq_sum = 0.0
    network_bonds = 0
    multi_bonds = 0

    for i, j, order in bonds:
        ai, aj = int(atoms[i]), int(atoms[j])
        ord_i = int(order)
        d_ij = bond_length_m(chem, ai, aj, ord_i)
        e_kj = bond_enthalpy_kJ_mol(chem, ai, aj, ord_i)
        v_ov = _sphere_cap_overlap(r_vdw[i], r_vdw[j], d_ij)
        v_mol -= v_ov

        # Morse harmonic stiffness: k = 2 * a^2 * D_e, with a ~ 1.8 / d_ij
        d_e_joule = (e_kj * 1000.0) / N_AVOGADRO
        a_morse = 1.8 / d_ij
        k_ij = 2.0 * (a_morse ** 2) * d_e_joule  # N/m

        bond_energies.append(e_kj)
        bond_lengths.append(d_ij)
        bond_stiffnesses.append(k_ij)

        if eneg is not None:
            d_chi = abs(float(eneg[ai]) - float(eneg[aj]))
            polarity_sq_sum += d_chi * d_chi

        vi = int(chem.elem_valence[ai])
        vj = int(chem.elem_valence[aj])
        if vi >= 2 and vj >= 2:
            network_bonds += 1
        if ord_i > 1:
            multi_bonds += 1

    v_mol = max(1e-30, v_mol)

    # Network connectivity fraction: only compounds with unsatisfied (open) valences
    # can polymerize into a 3D covalent network; saturated molecules (e.g. H2O, CH4, CO2,
    # C2H6O) are discrete molecular phases governed by intermolecular cohesion.
    n_bonds = len(bonds)
    used_val = [0] * n_atoms
    for i, j, order in bonds:
        used_val[i] += int(order)
        used_val[j] += int(order)
    total_val = sum(max(1, int(chem.elem_valence[int(a)])) for a in atoms)
    open_val = sum(max(0, int(chem.elem_valence[int(a)]) - used_val[idx_a]) for idx_a, a in enumerate(atoms))
    if n_atoms == 1:
        v0 = int(chem.elem_valence[int(atoms[0])])
        f_net = 1.0 if v0 >= 3 else (0.4 if v0 == 2 else 0.0)
    else:
        f_net = min(1.0, (open_val / max(1, total_val)) * 1.5) if open_val > 0 else 0.0

    # Network solids pack at covalent/ionic distances (smaller effective shell than molecular vdW)
    if f_net > 0.3:
        r_eff = [
            element_covalent_radius_m(chem, int(a)) + _VDW_INCREMENT_M * (1.0 - 0.55 * f_net)
            for a in atoms
        ]
        v_mol = sum((4.0 / 3.0) * math.pi * (r ** 3) for r in r_eff)
        for i, j, order in bonds:
            d_ij = bond_length_m(chem, int(atoms[i]), int(atoms[j]), int(order))
            v_mol -= _sphere_cap_overlap(r_eff[i], r_eff[j], d_ij)
        v_mol = max(1e-30, v_mol)

    packing = _PACKING_FRACTION_NET if f_net > 0.5 else _PACKING_FRACTION_MOL
    molar_vol_m3 = (N_AVOGADRO * v_mol) / packing
    density_kg_m3 = mass_kg_mol / molar_vol_m3

    # Cohesive vaporization enthalpy (kJ/mol):
    # 1. London dispersion scales with molecular van der Waals volume (~0.45 kJ/mol per A^3^0.78)
    # 2. Dipolar / H-bond cohesion scales with sum(|Delta chi|^2) (~7.8 kJ/mol per unit Delta chi^2)
    # 3. Covalent network cohesion adds f_net^2 * mean_bond_enthalpy
    v_ang3 = v_mol * 1e30
    dh_disp = 0.45 * (v_ang3 ** 0.78)
    dh_polar = 7.8 * polarity_sq_sum
    mean_e_bond = (sum(bond_energies) / n_bonds) if n_bonds > 0 else (
        bond_enthalpy_kJ_mol(chem, int(atoms[0]), int(atoms[0]), 1)
    )
    dh_net = (f_net ** 2) * mean_e_bond * 0.90
    dh_vap_kJ_mol = max(2.0, dh_disp + dh_polar + dh_net)

    # Trouton's rule (1884): Delta S_vap ~ 88 J/(mol K) (polar H-bonding raises slightly)
    ds_vap = 88.0 + min(18.0, 5.0 * polarity_sq_sum)
    boil_K = (dh_vap_kJ_mol * 1000.0) / ds_vap

    # Turnbull (1961) / Walden's rule: molecular Delta S_fus ~ 2.5*R (~21 J/mol/K), network ~ R
    ds_fus = R_GAS * (2.5 - 1.5 * f_net)
    # Fusion enthalpy ~ 0.14..0.22 of vaporization enthalpy (Beaman-Kauzmann T_m/T_b ~ 0.55..0.67)
    dh_fus_kJ_mol = dh_vap_kJ_mol * (0.14 + 0.08 * f_net)
    melt_K = min(boil_K * 0.90, (dh_fus_kJ_mol * 1000.0) / ds_fus)

    # Young's modulus (Pa): cohesive energy density + network covalent stiffness
    u_coh_pa = (dh_vap_kJ_mol * 1000.0) / molar_vol_m3  # cohesive energy density ~ GPa
    if n_bonds > 0:
        e_net_pa = sum(k / d for k, d in zip(bond_stiffnesses, bond_lengths)) / n_bonds
    else:
        d0 = 2.0 * element_covalent_radius_m(chem, int(atoms[0]))
        e0_j = (mean_e_bond * 1000.0) / N_AVOGADRO
        k0 = 2.0 * ((1.8 / d0) ** 2) * e0_j
        e_net_pa = k0 / d0
    youngs_modulus_Pa = max(1e6, 0.35 * u_coh_pa + (f_net ** 2) * e_net_pa)

    # Dulong-Petit (1819) molar heat capacity: 3 R per atom
    heat_capacity_J_mol_K = 3.0 * n_atoms * R_GAS
    heat_capacity_J_kg_K = heat_capacity_J_mol_K / mass_kg_mol

    # Debye-Slack kinetic phonon thermal conductivity: k = (1/3) * C_v * v_s * l
    c_v_vol = density_kg_m3 * heat_capacity_J_kg_K  # J / (m^3 K)
    v_sound = math.sqrt(youngs_modulus_Pa / max(1.0, density_kg_m3))
    mean_free_path = (molar_vol_m3 / (N_AVOGADRO * n_atoms)) ** (1.0 / 3.0)
    thermal_conductivity_W_m_K = (1.0 / 3.0) * c_v_vol * v_sound * mean_free_path

    # Band gap estimate (eV) for optical absorption (used by optics.py):
    # Covalent HOMO-LUMO gap ~ E_bond(eV) / (1 + 0.65 * pi_frac) + 0.8 * mean(|Delta chi|)
    if n_bonds > 0:
        f_multi = multi_bonds / n_bonds
        mean_d_chi = math.sqrt(polarity_sq_sum / n_bonds)
    else:
        f_multi = 0.0
        mean_d_chi = 0.0
    band_gap_eV = max(0.3, (mean_e_bond / EV_TO_KJ_MOL) / (1.0 + 0.65 * f_multi) + 0.8 * mean_d_chi)

    res = {
        "molar_mass_g_per_mol": float(molar_mass_g),
        "mass_kg_per_mol": float(mass_kg_mol),
        "molar_volume_m3_per_mol": float(molar_vol_m3),
        "density_kg_m3": float(density_kg_m3),
        "youngs_modulus_Pa": float(youngs_modulus_Pa),
        "melt_K": float(melt_K),
        "boil_K": float(boil_K),
        "heat_capacity_J_mol_K": float(heat_capacity_J_mol_K),
        "heat_capacity_J_kg_K": float(heat_capacity_J_kg_K),
        "thermal_conductivity_W_m_K": float(thermal_conductivity_W_m_K),
        "band_gap_eV": float(band_gap_eV),
        "structural_fraction": float(f_net),
    }
    cache[c] = res
    return res
