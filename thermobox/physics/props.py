"""Derived compound properties from graph chemistry and element physics.

Card P2: Pure, deterministic physical property calculations without neural networks.
Input is a compound graph (atoms: tuple of element ids, bonds: tuple of (i, j, order))
and an element table object with float arrays: mass, radius, eneg, valence, cp, bond_scale.

Contracts:
- bond_energy(elements, atoms, bonds)
- volume(elements, atoms, scale=1.0)
- density(elements, atoms, scale=1.0)
- hardness(elements, atoms, bonds, scale=1.0)
- stability(elements, atoms, bonds, T=1.0)
- polarity(elements, atoms, bonds)
- reactivity(elements, atoms, bonds, T=1.0)
- derive_properties(elements, atoms, bonds, T=1.0, energy_yield=0.0, body_composition=None)
- toxicity_against(body_cids_comp, substance_atoms, substance_bonds, elements, T=1.0, formation_energy_fn=None)
"""
from __future__ import annotations

import numpy as np

from thermobox.contracts import (
    PROP_DIM,
    P_ENERGY_YIELD,
    P_TOXICITY,
    P_NUTRITION,
    P_DENSITY,
    P_HARDNESS,
    P_STABILITY,
    P_THRESHOLD,
    P_RETENTION,
    P_POWER,
    P_DEFENSE,
)

K_B: float = 1.0  # Reduced Boltzmann constant


def bond_energy(elements, atoms, bonds) -> float:
    """Sum over bonds of order * sqrt(bond_scale_i * bond_scale_j) * (1 + 0.5 * |eneg_i - eneg_j|).

    Physical model:
    - Geometric mean sqrt(scale_i * scale_j) represents covalent overlap bond strength.
    - Factor (1 + 0.5 * |delta_eneg|) models Pauling ionic resonance stabilization:
      greater electronegativity difference polarizes the bond, increasing bond dissociation energy.
    - Multiplied linearly by bond order (1=single, 2=double, 3=triple).
    """
    if not bonds:
        return 0.0
    total = 0.0
    for bond in bonds:
        i, j, order = bond
        ei = atoms[i]
        ej = atoms[j]
        si = float(elements.bond_scale[ei])
        sj = float(elements.bond_scale[ej])
        eni = float(elements.eneg[ei])
        enj = float(elements.eneg[ej])
        e_bond = float(order) * np.sqrt(si * sj) * (1.0 + 0.5 * abs(eni - enj))
        total += e_bond
    return float(total)


def volume(elements, atoms, scale: float = 1.0) -> float:
    """Atomic volume model: sum of spherical atomic volumes from covalent radii.

    Formula: scale * sum_{a in atoms} (4/3 * pi * r_a^3).
    """
    if not len(atoms):
        return 0.0
    v = sum((4.0 / 3.0) * np.pi * (float(elements.radius[e]) ** 3) for e in atoms)
    return float(scale * v)


def density(elements, atoms, scale: float = 1.0) -> float:
    """Physical density = total mass / volume."""
    vol = volume(elements, atoms, scale=scale)
    if vol <= 1e-12:
        return 0.0
    mass = sum(float(elements.mass[e]) for e in atoms)
    return float(mass / vol)


def hardness(elements, atoms, bonds, scale: float = 1.0) -> float:
    """Hardness = bond energy density (bond energy / volume) saturating-normalised to 0..1 by tanh.

    Physical basis: cohesive energy density resists mechanical indentation/deformation.
    """
    vol = volume(elements, atoms, scale=scale)
    if vol <= 1e-12:
        return 0.0
    be = bond_energy(elements, atoms, bonds)
    return float(np.tanh(be / vol))


def stability(elements, atoms, bonds, T: float = 1.0) -> float:
    """Barrier proxy from the weakest bond relative to thermal energy at T.

    Formula: 1 - exp(-weakest_bond / (K_B * T)), normalised to 0..1.
    As T -> 0, thermal fluctuations cannot overcome the barrier (stability -> 1).
    As T -> inf, thermal energy dissociates bonds readily (stability -> 0).
    Falls monotonically with temperature T.
    """
    if T <= 1e-6:
        T = 1e-6

    if not bonds:
        if len(atoms) == 1:
            weakest = float(elements.bond_scale[atoms[0]])
        else:
            return 0.0
    else:
        bond_energies = []
        for i, j, order in bonds:
            ei = atoms[i]
            ej = atoms[j]
            si = float(elements.bond_scale[ei])
            sj = float(elements.bond_scale[ej])
            eni = float(elements.eneg[ei])
            enj = float(elements.eneg[ej])
            e_bond = float(order) * np.sqrt(si * sj) * (1.0 + 0.5 * abs(eni - enj))
            bond_energies.append(e_bond)
        weakest = min(bond_energies)

    u = max(0.0, weakest / (K_B * T))
    if u > 50.0:
        return 1.0
    return float(1.0 - np.exp(-u))


def polarity(elements, atoms, bonds) -> float:
    """Polarity = mean |delta eneg| over bonds."""
    if not bonds:
        return 0.0
    diffs = [abs(float(elements.eneg[atoms[i]]) - float(elements.eneg[atoms[j]])) for i, j, _ in bonds]
    return float(np.mean(diffs))


def reactivity(elements, atoms, bonds, T: float = 1.0) -> float:
    """Reactivity = 1 - stability weighted by unsaturated valence fraction.

    Unsaturated valence fraction represents available coordination sites / radical character.
    r = 1 - stability * (1 - f_unsat), bounded in [0, 1].
    """
    stab = stability(elements, atoms, bonds, T=T)
    if not len(atoms):
        return 0.0
    val_total = sum(float(elements.valence[e]) for e in atoms)
    if val_total <= 0.0:
        return float(1.0 - stab)

    used_val = [0.0] * len(atoms)
    for i, j, order in bonds:
        used_val[i] += float(order)
        used_val[j] += float(order)

    unsat_val = sum(max(0.0, float(elements.valence[atoms[i]]) - used_val[i]) for i in range(len(atoms)))
    f_unsat = min(1.0, unsat_val / val_total)

    r = 1.0 - stab * (1.0 - f_unsat)
    return float(np.clip(r, 0.0, 1.0))


def derive_properties(
    elements,
    atoms,
    bonds,
    T: float = 1.0,
    energy_yield: float = 0.0,
    body_composition: dict | None = None,
) -> np.ndarray:
    """Derive compound property vector of length PROP_DIM (float32).

    Fills thermobox.contracts property indices:
    - P_ENERGY_YIELD: pass-through
    - P_TOXICITY: reactive toxicity against body composition (default 0 without a body)
    - P_NUTRITION: fuel value = energy_yield * (1 - toxicity)
    - P_DENSITY: saturating-normalised density in 0..1 by tanh
    - P_HARDNESS: bond energy density normalised to 0..1 by tanh
    - P_STABILITY: barrier proxy relative to thermal energy in 0..1
    - P_THRESHOLD: phase switch = sigmoid(T - T_melt) with T_melt proportional to bond energy per atom
    - P_RETENTION: hysteresis proxy = stability * hardness
    - P_POWER: hardness * (0.25 + 0.5 * density) + 0.25 * energy / (1 + energy)
    - P_DEFENSE: hardness * (0.4 + 0.6 * density)
    All properties where baseline code expected 0..1 are bounded in [0, 1].
    """
    props = np.zeros(PROP_DIM, dtype=np.float32)

    # 1. Toxicity
    if body_composition is not None:
        tox = toxicity_against(body_composition, atoms, bonds, elements, T=T)
    else:
        tox = 0.0
    tox = float(np.clip(tox, 0.0, 1.0))

    # 2. Density, Hardness, Stability
    dense = float(np.clip(np.tanh(density(elements, atoms)), 0.0, 1.0))
    hard = float(np.clip(hardness(elements, atoms, bonds), 0.0, 1.0))
    stab = float(np.clip(stability(elements, atoms, bonds, T=T), 0.0, 1.0))

    # 3. Phase switch threshold (melting-like transition)
    n_atoms = len(atoms)
    if n_atoms > 0:
        if bonds:
            e_per_atom = bond_energy(elements, atoms, bonds) / float(n_atoms)
        else:
            e_per_atom = float(elements.bond_scale[atoms[0]])
    else:
        e_per_atom = 0.0
    t_melt = e_per_atom
    threshold = float(1.0 / (1.0 + np.exp(-np.clip(T - t_melt, -60.0, 60.0))))

    # 4. Retention (hysteresis proxy)
    retention = float(np.clip(stab * hard, 0.0, 1.0))

    # 5. Energy and Nutrition
    ey = float(energy_yield)
    nutrition = float(ey * (1.0 - tox))

    # 6. Power and Defense
    ey_pos = max(0.0, ey)
    power = hard * (0.25 + 0.5 * dense) + 0.25 * (ey_pos / (1.0 + ey_pos))
    defense = hard * (0.4 + 0.6 * dense)

    props[P_ENERGY_YIELD] = np.float32(ey)
    props[P_TOXICITY] = np.float32(tox)
    props[P_NUTRITION] = np.float32(nutrition)
    props[P_DENSITY] = np.float32(dense)
    props[P_HARDNESS] = np.float32(hard)
    props[P_STABILITY] = np.float32(stab)
    props[P_THRESHOLD] = np.float32(threshold)
    props[P_RETENTION] = np.float32(retention)
    props[P_POWER] = np.float32(np.clip(power, 0.0, 1.0))
    props[P_DEFENSE] = np.float32(np.clip(defense, 0.0, 1.0))

    return props


def toxicity_against(
    body_cids_comp,
    substance_atoms,
    substance_bonds,
    elements,
    T: float = 1.0,
    formation_energy_fn=None,
) -> float:
    """Compute reactive toxicity of a substance against a body composition in [0, 1].

    Body composition is a dict (or sequence) element_id -> mass fraction of essential structural elements.
    Toxicity emerges from candidate reactions between the substance and body constituents:
    (a) Sequestration: substance elements binding strongly to body elements, displacing them from
        native structure (using bond_scale and electronegativity complementarity).
    (b) Exothermic damage: heat released per unit mass when substance atoms recombine exothermically
        with body elements, evaluated via the bond_energy model.

    Invariants:
    - Depends on BOTH substance and body composition.
    - Zero when substance is chemically equal to the body structure.
    - Pure, deterministic arithmetic (no random numbers).
    """
    if isinstance(body_cids_comp, dict):
        body_dict = {int(k): float(v) for k, v in body_cids_comp.items() if float(v) > 0.0}
    else:
        body_dict = {int(k): float(v) for k, v in enumerate(body_cids_comp) if float(v) > 0.0}

    if not body_dict or not len(substance_atoms):
        return 0.0

    total_w = sum(body_dict.values())
    if total_w <= 0.0:
        return 0.0
    body_w = {k: v / total_w for k, v in body_dict.items()}

    # Substance element mass distribution
    sub_masses = [float(elements.mass[e]) for e in substance_atoms]
    total_sub_mass = sum(sub_masses)
    if total_sub_mass <= 1e-12:
        return 0.0

    sub_el_counts: dict[int, int] = {}
    for e in substance_atoms:
        sub_el_counts[e] = sub_el_counts.get(e, 0) + 1
    sub_w = {e: (count * float(elements.mass[e])) / total_sub_mass for e, count in sub_el_counts.items()}

    # Invariant: zero toxicity if substance composition equals body structure
    all_elements = set(body_w.keys()) | set(sub_w.keys())
    comp_diff_mass = sum(abs(sub_w.get(e, 0.0) - body_w.get(e, 0.0)) for e in all_elements)
    
    # The contract is mass fractions. Atom fractions are a different unit and
    # must never silently trigger the native-composition exemption.
    if comp_diff_mass < 1e-5:
        return 0.0

    def pair_energy(ei: int, ej: int) -> float:
        si = float(elements.bond_scale[ei])
        sj = float(elements.bond_scale[ej])
        eni = float(elements.eneg[ei])
        enj = float(elements.eneg[ej])
        return float(np.sqrt(si * sj) * (1.0 + 0.5 * abs(eni - enj)))

    # Native reference binding of body elements within body structure
    native_binding = {}
    for b, wb in body_w.items():
        native_binding[b] = sum(wb2 * pair_energy(b, b2) for b2, wb2 in body_w.items())

    # (a) Sequestration potential
    # If substance element s binds to body element b more strongly than b's native binding,
    # it sequesters b away from the organism's structural matrix.
    seq_total = 0.0
    for s in substance_atoms:
        seq_s = sum(
            body_w[b] * max(0.0, pair_energy(s, b) - native_binding[b])
            for b in body_w
            if b != s
        )
        seq_total += (float(elements.mass[s]) / total_sub_mass) * seq_s

    # (b) Exothermic recombination damage
    # Released heat per unit mass when substance atoms recombine with body elements
    used_bonds_energy = [0.0] * len(substance_atoms)
    for bi, bj, order in substance_bonds:
        e_b = float(order) * pair_energy(substance_atoms[bi], substance_atoms[bj])
        used_bonds_energy[bi] += 0.5 * e_b
        used_bonds_energy[bj] += 0.5 * e_b

    exo_total = 0.0
    for i, s in enumerate(substance_atoms):
        recomb_energy = sum(body_w[b] * pair_energy(s, b) for b in body_w)
        if s in body_w:
            baseline_e = max(used_bonds_energy[i], native_binding.get(s, 0.0))
        else:
            baseline_e = used_bonds_energy[i]
        delta_q = max(0.0, recomb_energy - baseline_e)
        exo_per_mass = delta_q / max(1e-6, float(elements.mass[s]))
        exo_total += (float(elements.mass[s]) / total_sub_mass) * exo_per_mass

    score = float(np.tanh(seq_total + exo_total))
    return float(np.clip(score, 0.0, 1.0))


def toxicity_against_batch(body_comp, atoms, bonds, elements):
    """Exact vectorization of toxicity_against for many bodies and one substance.

    Temperature is absent because the scalar susceptibility model currently
    has no kinetic temperature term. Concentration/contact dose belongs to
    the caller, not this intrinsic susceptibility score.
    """
    comp = np.maximum(np.asarray(body_comp, dtype=np.float64), 0.0)
    total = comp.sum(axis=1)
    w = comp / np.maximum(total[:, None], 1e-30)
    mass = np.asarray(elements.mass, dtype=np.float64)
    en = np.asarray(elements.eneg, dtype=np.float64)
    scale = np.asarray(elements.bond_scale, dtype=np.float64)
    pair = np.sqrt(scale[:, None] * scale[None, :]) * (1 + 0.5 * abs(en[:, None] - en[None, :]))
    native = w @ pair.T
    counts = np.bincount(atoms, minlength=len(mass))
    sub = counts * mass
    sub /= max(float(sub.sum()), 1e-30)
    seq = np.zeros(len(comp))
    exo = np.zeros(len(comp))
    used = np.zeros(len(atoms))
    for i, j, order in bonds:
        value = 0.5 * order * pair[atoms[i], atoms[j]]
        used[i] += value
        used[j] += value
    for s in np.flatnonzero(counts):
        displaced = np.maximum(pair[s][None, :] - native, 0.0)
        displaced[:, s] = 0.0
        seq += sub[s] * np.sum(w * displaced, axis=1)
    for i, s in enumerate(atoms):
        reference = np.where(w[:, s] > 0, np.maximum(used[i], native[:, s]), used[i])
        exo += mass[s] / max(float(np.sum(mass[list(atoms)])), 1e-30) * np.maximum(native[:, s] - reference, 0) / mass[s]
    score = np.tanh(seq + exo)
    score[(total <= 0) | (np.sum(abs(w - sub), axis=1) < 1e-5)] = 0.0
    return score
