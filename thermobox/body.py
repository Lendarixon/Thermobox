"""Pure CHNOPS accounting and private, finite-quantity valuation (float64).

The caller owns reference data, observation boundaries and transactions. These
functions never inspect a world, a chemistry database, an agent or a generator.
"""
from __future__ import annotations

import numpy as np


def _array(value, ndim, *, signed=False):
    a = np.array(value, dtype=np.float64, copy=True)
    if a.ndim != ndim or not np.isfinite(a).all() or (not signed and (a < 0).any()):
        raise ValueError("finite, nonnegative physical array of correct dimension required")
    return a


def _vectors(*values):
    arrays = tuple(_array(v, 1) for v in values)
    if any(a.shape != arrays[0].shape for a in arrays):
        raise ValueError("vector shapes differ")
    return arrays


def _scalar(value, *, signed=False):
    x = float(value)
    if not np.isfinite(x) or (not signed and x < 0):
        raise ValueError("finite scalar required; physical quantities cannot be negative")
    return x


def birth_composition(gene: int, profiles: np.ndarray) -> np.ndarray:
    """Interpolate two atom-per-birth reference rows using one byte; preserve zero nonrequired elements."""
    p = _array(profiles, 2)
    if (not isinstance(gene, (int, np.integer)) or not 0 <= gene <= 255
            or p.shape[0] != 2 or not p.shape[1] or not (p.sum(axis=1) > 0).all()):
        raise ValueError("byte gene and two positive reference profiles required")
    z = int(gene) / 255.0
    return (1 - z) * p[0] + z * p[1]


def body_status(body, birth):
    """Return adult deficit max(2*birth-body,0), functional fraction min(1,min(body/birth)), and limiting required index."""
    b, ref = _vectors(body, birth)
    required = np.flatnonzero(ref > 0)
    if not required.size:
        raise ValueError("birth must require matter")
    ratios = b[required] / ref[required]
    limiting = int(required[np.argmin(ratios)])
    return np.maximum(2 * ref - b, 0), float(min(1, ratios.min())), limiting


def turnover(body, birth, mass, demand, k_turn, k_maint):
    """Return remaining and emitted atoms from demand-derived physiological time, without mutation or energy credit."""
    b, ref, m = _vectors(body, birth, mass)
    demand, kt, km = (_scalar(x) for x in (demand, k_turn, k_maint))
    reference_mass = float(ref @ m)
    if reference_mass <= 0 or km <= 0:
        raise ValueError("positive reference mass and maintenance required")
    fraction = kt * demand / (km * reference_mass)
    if fraction >= 1:
        raise ValueError("physiological step fraction must be less than one")
    emitted = np.minimum(b, ref * fraction)
    return b - emitted, emitted


def split_body(body, parent_birth, child_birth, energy, next_work, mass):
    """Return equal parent/child body and energy halves iff parent has two own birth units and next-step work budgets fit; otherwise None."""
    b, parent, child, m = _vectors(body, parent_birth, child_birth, mass)
    e = _scalar(energy)
    work = _array(next_work, 1)
    if work.shape != (2,) or parent @ m <= 0 or child @ m <= 0:
        raise ValueError("two work budgets and positive birth masses required")
    half = b / 2
    if (b < 2 * parent).any() or ((child > 0) & (half == 0)).any() or (work > e / 2).any():
        return None
    return half.copy(), half.copy(), e / 2, e / 2


def retain_atoms(body, target, available, mass, k_syn):
    """Return retained atoms, surplus singleton atoms and assembly work for an available free-atom product vector."""
    b, t, supply, m = _vectors(body, target, available, mass)
    retained = np.minimum(np.maximum(t - b, 0), supply)
    return retained, supply - retained, float(_scalar(k_syn) * (retained @ m))


def retain_atoms_trusted(body, target, available, mass, k_syn):
    """retain_atoms for callers with validated float64 vectors: no copies or
    checks; identical arithmetic. Inputs are never mutated."""
    retained = np.minimum(np.maximum(target - body, 0), available)
    return retained, available - retained, float(k_syn * (retained @ mass))


def reaction_account(work, released, heat, delta_h, assembly):
    """Return signed agent-energy change and heat export, rejecting a chemically inconsistent supplied reaction result."""
    w, r, h, syn = (_scalar(x) for x in (work, released, heat, assembly))
    dh = _scalar(delta_h, signed=True)
    scale = max(1, abs(w), abs(dh), abs(r), abs(h))
    if abs(w - dh - r - h) > 32 * np.finfo(np.float64).eps * scale:
        raise ValueError("inconsistent reaction energy balance")
    return r - w - syn, h + syn


def reaction_account_trusted(work, released, heat, delta_h, assembly):
    """reaction_account for validated energy balances (resolution): no checks;
    identical arithmetic."""
    return released - work - assembly, heat + assembly


def extent_limit(stock, consumes, requested, energy, work_unit):
    """Return affordable reaction extent from carried amounts, positive stoichiometric inputs and upfront work per extent."""
    s, c = _vectors(stock, consumes)
    q, e, w = (_scalar(x) for x in (requested, energy, work_unit))
    positive = c > 0
    if not positive.any():
        raise ValueError("reaction requires a positive input")
    return float(min(q, np.min(s[positive] / c[positive]), e / w if w else q))


def replacement_prices(expense, supply):
    """Return minimum remembered energy/expected atom and a known mask; zero-supply columns have price zero and known False."""
    cost, atoms = _array(expense, 1), _array(supply, 2)
    if atoms.shape[0] != len(cost):
        raise ValueError("expense/supply route count mismatch")
    known = (atoms > 0).any(axis=0)
    if not len(cost):
        return np.zeros(atoms.shape[1]), known
    ratios = np.divide(cost[:, None], atoms, out=np.full(atoms.shape, np.inf), where=atoms > 0)
    return np.where(known, ratios.min(axis=0), 0), known.copy()


def replacement_prices_trusted(expense, supply):
    """replacement_prices for float64 non-negative arrays from decide_energy:
    no validation or copies; identical arithmetic. Handles the empty set."""
    known = (supply > 0).any(axis=0)
    if not len(expense):
        return np.zeros(supply.shape[1]), known
    ratios = np.divide(expense[:, None], supply,
                       out=np.full(supply.shape, np.inf), where=supply > 0)
    return np.where(known, ratios.min(axis=0), 0), known.copy()


def outcome_value(net_energy, delivered, deficit, prices, gamma, delay):
    """Value one believed joint work-and-atom outcome at its actual delay, capping atoms at residual need."""
    atoms, need, p = _vectors(delivered, deficit, prices)
    g = _scalar(gamma)
    if not 0 < g <= 1 or not isinstance(delay, (int, np.integer)) or delay < 0:
        raise ValueError("0 < gamma <= 1 and nonnegative integer delay required")
    return float(g ** int(delay) * (_scalar(net_energy, signed=True) + p @ np.minimum(atoms, need)))


def _plan_candidate(stock, consumes, delivered, net, upfront, need, prices, energy, mass, k_syn):
    """One candidate, ending at the next physical or deficit breakpoint."""
    positive = consumes > 0
    q = float(np.min(stock[positive] / consumes[positive]))
    filling = (delivered > 0) & (need > 0)
    if filling.any():
        q = min(q, float(np.min(need[filling] / delivered[filling])))
    active = delivered * filling
    unit_work = upfront + k_syn * float(active @ mass)
    q = extent_limit(stock, consumes, q, energy, unit_work)
    kept = np.minimum(need, q * delivered)
    assembly = k_syn * float(kept @ mass)
    value = q * net - assembly + float(prices @ kept)
    return q, kept, assembly, value


def processing_value(stock, consumes, delivered, net, upfront, deficit, prices, energy, assembly_mass, k_syn, gamma):
    """Return a deterministic feasible greedy portfolio value; rows are private intake routes, columns carried compounds/elements as applicable."""
    s, need, p, m = (_array(x, 1) for x in (stock, deficit, prices, assembly_mass))
    inputs, atoms = _array(consumes, 2), _array(delivered, 2)
    n, w = _array(net, 1, signed=True), _array(upfront, 1)
    e, syn, g = (_scalar(x) for x in (energy, k_syn, gamma))
    k = len(n)
    if (inputs.shape != (k, len(s)) or atoms.shape != (k, len(need)) or w.shape != (k,)
            or p.shape != need.shape or m.shape != need.shape or not 0 < g <= 1
            or (k and not (inputs > 0).any(axis=1).all())):
        raise ValueError("incompatible portfolio shapes, gamma or input-free route")
    # Products never reenter this planning inventory. A row missing an input
    # now cannot become feasible later; removing it preserves every choice and
    # tie while avoiding K*K work over all the remembered, absent goods.
    possible = ((inputs == 0) | (s > 0)).all(axis=1)
    inputs, atoms, n, w = inputs[possible], atoms[possible], n[possible], w[possible]
    k = len(n)
    if not k:
        return 0.0
    # Greedy portfolio loop in numba (same rules; reference NumPy version kept in tests/test_body_fast.py).
    from .body_fast import planner
    return float(planner(s, np.ascontiguousarray(inputs), np.ascontiguousarray(atoms), np.ascontiguousarray(n),
                         np.ascontiguousarray(w), need, p, m, float(e), float(syn), float(g)))


def processing_value_trusted(stock, consumes, delivered, net, upfront, deficit, prices, energy, assembly_mass,
                             k_syn, gamma, energy_cap=np.inf):
    """processing_value for internal callers whose float64 arrays are built and validated once
    (decide_energy.BodySnapshot): no per-call copies or checks; identical arithmetic."""
    from .body_fast import planner
    if not len(net):
        return 0.0
    return float(planner(stock, consumes, delivered, net, upfront, deficit, prices, assembly_mass,
                         float(energy), float(k_syn), float(gamma), float(energy_cap)))


def exchange_surplus(before, after, charged_work=0.0):
    """Return after-before-charged_work for the same agent's frozen portfolio evaluator, independent of acquisition method."""
    return _scalar(after, signed=True) - _scalar(before, signed=True) - _scalar(charged_work)
