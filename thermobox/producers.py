"""Oxygenic primary production: physics -> chemistry -> biology, no fitted rates.

One consistent system. Every number below is world data with a source, or is
derived from world data through the formation engine. There are no lookup
tables of biomes, no Lotka-Volterra coefficients and no tuned efficiencies.

World data (class P) and sources
--------------------------------
- Stellar photon: mean photosynthetically active photon energy
  MEAN_PHOTON_ENERGY_KJ_MOL = 218.0 kJ/mol (~550 nm, near the solar spectral
  peak; E = h c N_A / lambda; solar spectrum e.g. ASTM G173). Converted to
  simulation units with RT from thermobox/data/real_elements.json
  (2.4790 kJ/mol at 298.15 K), never a hardcoded divisor.
- Quantum requirement: PHOTONS_PER_C = 8 photons per fixed C (minimum of the
  oxygenic Z-scheme: 4 photons at photosystem II plus 4 at photosystem I per
  O2 evolved / CO2 fixed; Emerson & Arnold 1932; Hill & Bendall 1960). This
  is a rate cap (fewest photons physically possible), not an efficiency.
- Producer machinery stoichiometry: N/P/S per fixed C from
  thermobox/data/body_chnops_v1.json (P/C and S/C from its reference dry-mass
  composition; N/C as the mean of its two CHON endpoints). Cross-check: the
  marine Redfield ratio C:N:P = 106:16:1 (Redfield 1934).
- Temperature kinetics: the same Arrhenius factor as thermobox/planet_gen.py
  (exp(-Ea/(R T)) normalised to 1 at T = 1, i.e. 298.15 K), with Ea derived
  from the life-basis self-bond enthalpy in the real bond table
  (planet_gen.kinetics_ea_kJ_per_mol).
- Chemistry: bond enthalpies, valences and masses from
  thermobox/data/real_elements.json; solvent H2O from
  thermobox/data/solvents.json. Element indices are always resolved through
  chem.element_symbols, never assumed.

Food is DERIVED, not named: search_food enumerates small C/H/O(/N) graphs,
keeps those formable from the cell's inorganic matter (CO2 + H2O + N2, with
a positive uphill formation enthalpy paid from sunlight) and ranks them by
the energy released per unit mass on complete aerobic oxidation, with the
engine's own formation energies and engine-validated balanced reactions.
An edibility filter requires one event's engine activation to be payable
from the world's minimum initial free-energy endowment (Sim starts agents at
55..85 x base_metab); otherwise no agent could ever take the first bite.

The producer reaction for the winning food (a CO2 + b H2O + c N2
-> k food + d O2, small-integer balanced, derived) is applied per cell with:
  rate = min(photon cap, solar-affordability cap, inorganic hard caps)
         x Arrhenius(T) x Liebig catalytic factor (N/P/S availability),
  paid   = rate x uphill formation enthalpy, from the cell's solar budget,
  export = paid - (stored H change), the standard formation-ledger rule, so
  the mass and energy ledgers stay exact.
Unfixed inorganic C/H/O/N atoms are debited from the cell stock; the food
goes to the producer biomass pool and O2 to the cell's compound store, where
weathering returns it to stock. Consumers burn that O2 through the aerobic
oxidation routes in chem.contact_routes, returning CO2/H2O to the cell.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import planet_gen

DATA_DIR = Path(__file__).resolve().parent / "data"

# --- world data -------------------------------------------------------------
# Mean PAR photon, ~550 nm: E = h c N_A / lambda = 0.119626 / 550e-9 J/mol.
MEAN_PHOTON_ENERGY_KJ_MOL = 218.0
# Minimum quantum requirement of oxygenic photosynthesis (see module doc).
PHOTONS_PER_C = 8
# Minimum initial free-energy endowment of a new agent, in units of
# base_metab (Sim endows uniform(55, 85) x base_metab). Food whose engine
# activation exceeds this can never be eaten by anyone.
MIN_ENDOWMENT = 55.0


def _rt():
    data = json.loads((DATA_DIR / "real_elements.json").read_text(encoding="utf-8"))
    return float(data["RT_kJ_per_mol"])


def photon_energy_RT():
    """Mean stellar photon energy in simulation (RT) units."""
    return float(MEAN_PHOTON_ENERGY_KJ_MOL) / _rt()


def _symbols(chem):
    syms = list(getattr(chem, "element_symbols", None) or [])
    if not all(s in syms for s in ("C", "H", "O", "N")):
        raise ValueError("producers require the real element set (C/H/O/N)")
    return syms


def _body_ratios():
    """N/P/S atoms per C atom of producer machinery, from the body data file."""
    data = json.loads((DATA_DIR / "body_chnops_v1.json").read_text(encoding="utf-8"))
    chon = np.asarray(data["CHON_endpoints"], dtype=np.float64)
    n_per_c = float(chon[:, 3].mean())  # C-normalised rows; N is column 4
    return (n_per_c, float(data["P_per_C"]), float(data["S_per_C"]))


def solvent_h2o_symbols():
    """Element symbols of the H2O solvent entry (world data, solvents table)."""
    data = json.loads((DATA_DIR / "solvents.json").read_text(encoding="utf-8"))
    for solv in data["solvents"]:
        if solv["name"] == "H2O":
            return list(solv["elements"])
    raise ValueError("H2O solvent entry missing")


def carbon_index(chem):
    """Index of the life-basis element C (planet_gen picks C; resolved, not assumed)."""
    return int(_symbols(chem).index("C"))


def ensure_oxidant(chem):
    """Intern (or find) the producer-emitted dioxygen O=O and return its cid.

    O is resolved as the non-H element of the H2O solvent entry, never by an
    assumed element index. The caller designates it as the atmospheric
    oxidant (chem.ox_cid), which activates the aerobic oxidation routes.
    """
    syms = _symbols(chem)
    h2o = solvent_h2o_symbols()
    others = [s for s in h2o if s != "H"]
    if len(others) != 1 or others[0] not in syms:
        raise ValueError("H2O solvent oxygen not in element set")
    o = syms.index(others[0])
    return int(chem.intern((o, o), ((0, 1, 2),)))


def _precursor_cids(chem):
    """Intern CO2, H2O and N2 (inorganic matter) and return their cids."""
    syms = _symbols(chem)
    c, h, o, n = (syms.index(s) for s in ("C", "H", "O", "N"))
    co2 = int(chem.intern((c, o, o), ((0, 1, 2), (0, 2, 2))))
    h2o = int(chem.intern((o, h, h), ((0, 1, 1), (0, 2, 1))))
    n2 = int(chem.intern((n, n), ((0, 1, 3),)))
    return co2, h2o, n2


def _candidates(chem):
    """Fixed small C/H/O(/N) graphs as (name, atoms, bonds) with indices."""
    syms = _symbols(chem)
    c, h, o, n = (syms.index(s) for s in ("C", "H", "O", "N"))
    out = [
        ("CH2O", (c, h, h, o), ((0, 1, 1), (0, 2, 1), (0, 3, 2))),
        ("CH4O", (c, h, h, h, o, h),
         ((0, 1, 1), (0, 2, 1), (0, 3, 1), (0, 4, 1), (4, 5, 1))),
        ("CH2O2", (c, h, o, o, h),
         ((0, 1, 1), (0, 2, 2), (0, 3, 1), (3, 4, 1))),
        ("C2H4O", (c, c, h, h, h, h, o),
         ((0, 1, 1), (0, 2, 1), (0, 3, 1), (0, 4, 1), (1, 5, 1), (1, 6, 2))),
        ("C2H6O", (c, c, h, h, h, h, h, o, h),
         ((0, 1, 1), (0, 2, 1), (0, 3, 1), (0, 4, 1),
          (1, 5, 1), (1, 6, 1), (1, 7, 1), (7, 8, 1))),
        ("C2H4O2", (c, c, h, h, h, o, o, h),
         ((0, 1, 1), (1, 2, 1), (1, 3, 1), (1, 4, 1),
          (0, 5, 2), (0, 6, 1), (6, 7, 1))),
        ("CH3NO", (c, h, o, n, h, h),
         ((0, 1, 1), (0, 2, 2), (0, 3, 1), (3, 4, 1), (3, 5, 1))),
        ("C2H5NO2", (n, c, c, h, h, o, o, h, h, h),
         ((0, 1, 1), (1, 2, 1), (2, 5, 2), (2, 6, 1), (6, 7, 1),
          (0, 8, 1), (0, 9, 1), (1, 3, 1), (1, 4, 1))),
        ("CH4N2O", (c, o, n, n, h, h, h, h),
         ((0, 1, 2), (0, 2, 1), (0, 3, 1),
          (2, 4, 1), (2, 5, 1), (3, 6, 1), (3, 7, 1))),
        ("C3H6O3", (c, c, c, h, h, h, h, h, h, o, o, o),
         ((0, 1, 1), (1, 2, 1), (0, 9, 1), (1, 10, 1), (2, 11, 2),
          (2, 5, 1), (0, 3, 1), (0, 4, 1), (1, 6, 1), (9, 7, 1), (10, 8, 1))),
    ]
    return out


def formation_coefficients(nC, nH, nN, nO):
    """Small integers (a, b, c, k, d) with a CO2 + b H2O + c N2 -> k food + d O2.

    Balanced and d > 0 (oxygenic). Tries k = 1, 2, 4; None if impossible.
    """
    for k in (1, 2, 4):
        a = k * nC
        if (k * nH) % 2 or (k * nN) % 2:
            continue
        b, cc = k * nH // 2, k * nN // 2
        rest = 2 * a + b - k * nO
        if rest % 2 or rest // 2 <= 0:
            continue
        return (a, b, cc, k, rest // 2)
    return None


def _counts_vec(chem, cid):
    return np.bincount(chem.graph(int(cid))[0], minlength=chem.n_elements)


def search_food(chem, base_metab=1.0, *, event_parcels=1.0):
    """Rank edible producer-biomass compounds; return (winner, edible, ranking).

    Entries are plain dicts: name, cid, counts, H, mass, dH_form (per food
    molecule, vs CO2/H2O/N2), dH_comb (per food molecule, complete aerobic
    oxidation), yield_per_mass, work (engine activation of the oxidation),
    affordable, formation/combustion coefficients. edible holds the affordable
    entries, ranking all scored ones; both sorted by (-yield_per_mass,
    n_atoms, cid). The designated oxidant (chem.ox_cid) is set to O2.
    """
    from .energy import required_work

    syms = _symbols(chem)
    iC, iH, iO, iN = (syms.index(s) for s in ("C", "H", "O", "N"))
    o2 = ensure_oxidant(chem)
    chem.ox_cid = int(o2)
    co2, h2o, n2 = _precursor_cids(chem)
    H = {c: float(chem.formation_energy(int(c))) for c in (o2, co2, h2o, n2)}
    cap = float(MIN_ENDOWMENT) * float(base_metab)
    if not np.isfinite(event_parcels) or event_parcels <= 0:
        raise ValueError('event_parcels must be finite and positive')
    ranking = []
    for name, atoms, bonds in _candidates(chem):
        try:
            cid = int(chem.intern(tuple(atoms), tuple(bonds)))
        except ValueError:
            continue  # absent from the real bond table: not formable here
        counts = _counts_vec(chem, cid)
        nC, nH, nN, nO = (int(counts[i]) for i in (iC, iH, iN, iO))
        if nC < 1 or nH < 1 or nO < 1:
            continue  # carbohydrate-like: life element with H and O
        if any(e not in (iC, iH, iO, iN) for e in chem.graph(cid)[0]):
            continue
        form = formation_coefficients(nC, nH, nN, nO)
        if form is None:
            continue
        a, b, cc, k, d = form
        dH_form = (k * float(chem.formation_energy(cid)) + d * H[o2]
                   - a * H[co2] - b * H[h2o] - cc * H[n2]) / k
        if not np.isfinite(dH_form) or dH_form <= 0:
            continue  # must be uphill: sunlight pays for it
        # Complete aerobic oxidation, integer balanced, engine reaction law.
        scored = None
        for kk in (1, 2, 4, 8):
            if (kk * nH) % 2 or (kk * nN) % 2:
                continue
            kC, kH, kN = kk * nC, kk * nH // 2, kk * nN // 2
            rest = 2 * kC + kH - kk * nO
            if rest % 2 or rest // 2 <= 0:
                continue
            qq = rest // 2
            try:
                rxn = chem._reaction({cid: kk, o2: qq},
                                     [co2] * kC + [h2o] * kH + [n2] * kN, ())
            except Exception:
                continue
            drop = -float(rxn.dG) / kk
            if not np.isfinite(drop) or drop <= 0:
                continue
            work = float(required_work(float(rxn.dG), float(rxn.barrier)))
            scored = (drop, work, kk, qq, kC, kH, kN)
            break
        if scored is None:
            continue
        drop, work, kk, qq, kC, kH, kN = scored
        mass = float(chem.mass(cid))
        ranking.append(dict(name=name, cid=cid, n_atoms=len(atoms),
                            counts={int(e): int(counts[e]) for e in range(chem.n_elements) if counts[e]},
                            H=float(chem.formation_energy(cid)), mass=mass,
                            dH_form=float(dH_form), dH_comb=float(-drop),
                            yield_per_mass=float(drop / mass), work=float(work),
                            affordable=bool(work * event_parcels <= cap),
                            form_coeffs=(a, b, cc, k, d),
                            comb_coeffs=(kk, qq, kC, kH, kN)))
    if not ranking:
        raise ValueError("no formable edible biomass compound found")
    edible = [r for r in ranking if r["affordable"]]
    if not edible:
        raise ValueError("no edible biomass: every oxidation activation "
                         "exceeds the initial endowment")
    edible.sort(key=lambda r: (-r["yield_per_mass"], r["n_atoms"], r["cid"]))
    ranking.sort(key=lambda r: (-r["yield_per_mass"], r["n_atoms"], r["cid"]))
    return edible[0], edible, ranking


def describe(chem, food_cid):
    """Precompute per-molecule producer parameters for the winning food."""
    syms = _symbols(chem)
    iC, iH, iO, iN = (syms.index(s) for s in ("C", "H", "O", "N"))
    o2 = ensure_oxidant(chem)
    co2, h2o, n2 = _precursor_cids(chem)
    counts = _counts_vec(chem, int(food_cid)).astype(np.float64)
    nC, nH, nN, nO = (float(counts[i]) for i in (iC, iH, iN, iO))
    form = formation_coefficients(int(nC), int(nH), int(nN), int(nO))
    if form is None:
        raise ValueError("winning food has no oxygenic formation route")
    a, b, cc, k, d = form
    H_food = float(chem.formation_energy(int(food_cid)))
    H_o2 = float(chem.formation_energy(int(o2)))
    H = {int(co2): float(chem.formation_energy(int(co2))),
         int(h2o): float(chem.formation_energy(int(h2o))),
         int(n2): float(chem.formation_energy(int(n2)))}
    dH_form = (k * H_food + d * H_o2 - a * H[int(co2)]
               - b * H[int(h2o)] - cc * H[int(n2)]) / k
    dH_atoms = H_food + (d / k) * H_o2  # stock atoms are the H = 0 reference
    need = {iC: nC, iH: nH, iO: (2 * a + b) / k}
    if nN > 0:
        need[iN] = 2 * cc / k
    n_per_c, p_per_c, s_per_c = _body_ratios()
    catalytic = {}
    if nN <= 0:
        catalytic[iN] = n_per_c * nC
    # P/S machinery needs use the chemistry's own P/S indices when present.
    for sym, ratio in (("P", p_per_c), ("S", s_per_c)):
        if sym in syms:
            catalytic[syms.index(sym)] = float(ratio) * nC
    return dict(food=int(food_cid), o2=int(o2), co2=int(co2), h2o=int(h2o),
                n2=int(n2), eC=int(iC), eH=int(iH), eO=int(iO), eN=int(iN),
                nC=float(nC), a=int(a), b=int(b), c=int(cc), k=int(k),
                d=int(d), need={int(e): float(v) for e, v in need.items()},
                catalytic={int(e): float(v) for e, v in catalytic.items()},
                dH_form=float(dH_form), dH_atoms=float(dH_atoms),
                H_food=float(H_food), H_o2=float(H_o2),
                photon_RT=float(photon_energy_RT()),
                photons_per_C=int(PHOTONS_PER_C))


def default_Ea():
    """Kinetic barrier from the life-basis bond data at reference T."""
    life = planet_gen.choose_life_basis(planet_gen.T_REF_K)["element"]
    return float(planet_gen.kinetics_ea_kJ_per_mol(life))


def wire(sim, food_cid):
    """Attach producer parameters and planet fields to the ecology (body mode)."""
    eco = sim.eco
    eco.producer = describe(sim.chem, int(food_cid))
    T, insol, Ea = None, None, None
    for layer in getattr(sim, "layers", []):
        terrain = getattr(layer, "terrain", None)
        planet = getattr(layer, "planet", None)
        if not isinstance(terrain, dict) or not planet:
            continue
        try:
            t_k = np.asarray(terrain["temperature_K"], dtype=np.float64)
            T = np.maximum(t_k / planet_gen.T_REF_K, 1e-6).ravel()
            insol = np.asarray(terrain["insol"], dtype=np.float64).ravel()
            Ea = float(planet["Ea_kJ_per_mol"])
        except Exception:
            continue
        break
    eco._producer_T = None if T is None else np.ascontiguousarray(T, dtype=np.float64)
    eco._producer_insol = None if insol is None else np.ascontiguousarray(insol, dtype=np.float64)
    eco._producer_Ea = default_Ea() if Ea is None else float(Ea)
    eco.producer_mode = True


def fixation_rate(eco, budget=None):
    """Per-cell food parcels/tick from the same physical production law.

    Pure preview: no matter or energy is transferred. The budget supplied by
    Sim already includes solar_factor; callers can preview it before a tick.
    """
    p, n = eco.producer, eco.n_cells
    if budget is None:
        budget = eco._solar_budget
    if budget is None:
        budget = np.full(n, float(eco.sunlight), dtype=np.float64)
    stock = np.asarray(eco.stock, dtype=np.float64)
    budget = np.asarray(budget, dtype=np.float64)
    # SI worlds open the solar budget with the latitude/insolation factor already applied
    # (world_geo sets eco.solar_factor); count insolation once.
    if getattr(eco, 'solar_factor', None) is not None or eco._producer_insol is None:
        insol = np.ones(n)
    else:
        insol = np.asarray(eco._producer_insol, dtype=np.float64)
    photons = budget * insol / float(p['photon_RT'])
    g_photon = photons / (p['photons_per_C'] * p['nC'])
    # Kinetics (temperature, N/P/S machinery) set the rate the producers can sustain; it can only
    # LOWER production below the hard limits (photons, solar work, finite atoms) - limiting factors.
    kin = np.ones(n)
    rt = float(planet_gen.load_real_elements()['RT_kJ_per_mol'])
    if eco._producer_T is not None:
        t = np.maximum(np.asarray(eco._producer_T, dtype=np.float64), 1e-6)
        kin = kin * np.exp(-eco._producer_Ea / (rt * t) + eco._producer_Ea / rt)
    if p['catalytic']:
        factor = np.ones(n)
        for e, v in p['catalytic'].items():
            if v > 0:
                factor = np.minimum(factor, stock[:, e] / (stock[:, e] + v))
        kin = kin * factor
    g = np.minimum(g_photon, g_photon * kin)
    g = np.minimum(g, budget / p['dH_form'])
    for e, v in p['need'].items():
        if v > 0:
            g = np.minimum(g, stock[:, e] / v)
    return np.maximum(g, 0.)


def step(eco):
    """One producer tick: grow biomass from inorganic stock on solar pay.

    Mass-conserving per element (every debited atom reappears in biomass or
    O2); energy-ledger exact (paid solar minus stored-H change is exported).
    Deterministic: fixed-order vector ops, cells ascending for O2 storage.
    """
    p = eco.producer
    n = eco.n_cells
    food, o2 = int(p["food"]), int(p["o2"])
    need = {int(e): float(v) for e, v in p["need"].items()}
    catalytic = {int(e): float(v) for e, v in p["catalytic"].items()}
    cost = float(p["dH_form"])
    dH_atoms = float(p["dH_atoms"])
    nC = float(p["nC"])
    o2_per_food = float(p["d"]) / float(p["k"])
    budget = eco._solar_budget
    if budget is None:
        budget = np.full(n, float(eco.sunlight), dtype=np.float64)

    stock = np.asarray(eco.stock, dtype=np.float64)
    p0 = np.asarray(eco.bio[:, 0], dtype=np.float64)

    # --- grazer pool removal: recycle any residual grazer atoms to stock ---
    g1 = np.asarray(eco.bio[:, 1], dtype=np.float64)
    if bool((g1 != 0).any()):
        eco._ensure_atom_counts()
        counts = np.asarray(eco._atom_counts, dtype=np.float64)
        grazer = int(eco.bio_cids[1])
        add = g1[:, None] * counts[grazer][None, :]
        eco.stock[:] = (stock + add).astype(eco.stock.dtype)
        stock = np.asarray(eco.stock, dtype=np.float64)
        eco.bio[:, 1] = 0.0

    g = fixation_rate(eco, budget)
    # --- pay from the cell budget (never exceed it) --------------------------
    paid = g * cost
    over = paid > np.asarray(budget, dtype=np.float64)
    if bool(over.any()):
        g[over] = np.asarray(budget, dtype=np.float64)[over] / cost
        paid = g * cost
    budget = np.asarray(budget, dtype=np.float64) - paid
    if eco._solar_budget is not None:
        eco._solar_budget = np.ascontiguousarray(budget, dtype=np.float64)
    # --- commit: stock atoms -> biomass + O2 --------------------------------
    for e, v in need.items():
        stock[:, e] = stock[:, e] - g * v
    eco.stock[:] = stock.astype(eco.stock.dtype)
    eco.bio[:, 0] = (p0 + g).astype(eco.bio.dtype)
    o2qty = g * o2_per_food
    _emit_compound(eco, o2, o2qty)
    eco._formation_export += float(np.sum(paid - dH_atoms * g))
    # Cumulative cycle diagnostics (floats; absent on old checkpoints).
    eco._producer_C_fixed = float(getattr(eco, "_producer_C_fixed", 0.0)
                                  + np.sum(g) * nC)
    eco._producer_O2_out = float(getattr(eco, "_producer_O2_out", 0.0)
                                 + np.sum(o2qty))
    # --- producer litter: biomass turns over by the inherited stability law -
    retention = float(np.asarray(eco.weathering_retention(food)).reshape(-1)[0])
    litter = np.asarray(eco.bio[:, 0], dtype=np.float64) * (1.0 - retention)
    litter = np.where(litter > 1e-12, litter, 0.0)
    if bool((litter > 0).any()):
        eco.bio[:, 0] = (np.asarray(eco.bio[:, 0], dtype=np.float64)
                         - litter).astype(eco.bio.dtype)
        _emit_compound(eco, food, litter)


def _emit_compound(eco, cid, qty):
    """Vectorised placement into waste rows, mirroring _store_formation bits.

    Same-cell merge adds float32(qty) to the float64 old quantity and stores
    float32; full rows spill to the coalescing overflow in ascending cells.
    Deterministic: every per-element op matches the scalar path exactly.
    """
    cid = int(cid)
    qty = np.asarray(qty, dtype=np.float64)
    cells = np.flatnonzero(qty > 0)
    if not len(cells):
        return
    rows_c, rows_q = eco.waste_cid, eco.waste_qty
    add = qty[cells].astype(eco.waste_qty.dtype)
    match = (rows_c[cells] == cid)
    has_match = match.any(axis=1)
    if bool(has_match.any()):
        slot = match.argmax(axis=1)[has_match]
        cc = cells[has_match]
        old = rows_q[cc, slot].astype(np.float64)
        rows_q[cc, slot] = (old + add[has_match]).astype(rows_q.dtype)
    rest = cells[~has_match]
    if len(rest):
        free = ((rows_c[rest] < 0) | (rows_q[rest] <= 0))
        has_free = free.any(axis=1)
        if bool(has_free.any()):
            slot = free.argmax(axis=1)[has_free]
            cc = rest[has_free]
            rows_c[cc, slot] = cid
            rows_q[cc, slot] = add[~has_match][has_free]
        rest = rest[~has_free]
    for cell, q in zip(rest.tolist(), qty[rest].tolist()):
        key = (int(cell), cid)
        eco.overflow[key] = float(eco.overflow.get(key, 0.0)) + float(q)
