"""K3b: one reaction kinetics for all matter in a pool cell (unified mode).

Species present in a cell = its lumps plus the cell's atmosphere share.

Atmosphere model (documented):
- The atmosphere is an infinite-reservoir oxidiser. Its per-cell share is
  treated as follows: the pool's ``ox_cid`` (dimer of the commonest element,
  seeded in ``PoolLayer``) is assumed present in EVERY cell with unbounded
  quantity. Reaction extent involving ``ox_cid`` is therefore limited only by
  the lump co-reactants (fuel-limited); consumption/production of ``ox_cid``
  is booked to the global balances ``_atm_atoms`` (element counts) and
  ``_atm_H`` (formation energy), exactly like the legacy burn path, so the
  sim ledger stays closed (negative ``_atm_atoms`` = net mass taken from the
  infinite reservoir).
- Additionally each element-species (free-atom cid ``e < n_elements``) is
  treated as a reactant pool with quantity
  ``max(0, _atm_atoms[e]) / C`` (per-cell share of the net atmospheric
  balance). Free atoms carry no bonds, so ``chem.exchange_reactions`` with
  them yields no reactions; they are listed for completeness and never fire.
- Every other reactant must be lump-present in the cell. Reactions whose
  consumes are purely atmospheric (no lump reactant) are skipped: an infinite
  reservoir must not create lump mass from nothing.
- Gaseous products (compounds with ``len(atoms) <= 2``, same rule as the
  legacy burn path) are not tabled; their mass/formation energy goes to the
  global atmosphere balances and their sensible-heat share goes into the
  cell ``U``. All other products become lumps.

Rate law (per tick, deterministic, no thresholds):
- ``Ea = rxn.barrier`` (the ``Chem`` barrier mode decides; unified mode is
  meant for ``barrier="bonds"`` and warns otherwise).
- ``T_local`` = C-weighted mean temperature of the reacting lumps
  (``C_lump = 3*K_B*natoms*qty``, ``T_lump = U_lump/C_lump``); when a
  reaction involves the atmospheric oxidiser its temperature (cell ``T``)
  is used only as a fallback when there is no lump reactant.
- ``k = exp(-Ea / T_local)`` per tick; ``extent = k * min(q_r/nu_r)`` over
  finite reactants, further limited so no quantity and no heat goes
  negative (endothermic ``dH > 0`` draws its heat from the reacting lumps;
  if the reactants' sensible heat per extent cannot fund ``dH`` the reaction
  is skipped).
- Reactants' sensible heat plus released heat (``-dH*extent``) is routed to
  the product lumps in proportion to their ``C`` (gas share warms the cell).
- Pairs are processed in deterministic sorted-cid order; each cached
  ``exchange_reactions(a, b)`` list is already sorted. No random numbers are
  drawn here; the only RNG in the pool remains ``pool.rng`` (unused here).

Ignitions metric (unified): a cell counts as ignited when kinetics leaves a
lump hotter than it was at the start of the tick through net exothermic
release (released heat exceeding the heat removed with the reactants). The
pool keeps the legacy metric names (``pool_ignitions`` = distinct cells ever
ignited, ``pool_burned_mass`` = lump mass consumed by kinetics,
``pool_fire_events`` = reaction applications) so reports stay comparable.
"""
from __future__ import annotations

import math
import warnings

from .physics.thermo import K_B


def _is_gas(chem, cid: int) -> bool:
    try:
        atoms, _ = chem.graph(int(cid))
        return len(atoms) <= 2
    except Exception:
        return False


def _natoms(pool, cid: int) -> float:
    try:
        return float(sum(pool._counts(int(cid))))
    except Exception:
        try:
            return float(len(pool.sim.chem.graph(int(cid))[0]))
        except Exception:
            return 0.0


def _lump_slots(pool, cell: int, cid: int):
    out = []
    for s in range(pool.K):
        if int(pool.pool_cid[cell, s]) == int(cid) and float(pool.pool_qty[cell, s]) > 0:
            out.append(s)
    return out


def _kinetic_add(pool, cell: int, cid: int, qty: float, heat: float):
    """Insert kinetics product directly (no cell-T endowment).

    Gas -> atmosphere balances + heat to cell U. Lump -> merge into same-cid
    slot, else empty slot, else scored eviction (same victim rule as put:
    lowest mass x stability moved to a neighbour holding it, else dissolved
    into eco.stock). Returns True if tabled (or gas), False if deferred to
    eco.overflow (unpaid endothermic mineralization of the victim).
    """
    chem = pool.sim.chem
    cell = int(cell)
    cid = int(cid)
    qty = float(qty)
    heat = float(heat)
    if not qty > 0:
        if heat != 0.0:
            pool.U[cell] = float(pool.U[cell]) + heat
        return True
    if _is_gas(chem, cid):
        try:
            pool._atm_atoms = pool._atm_atoms + pool._counts(cid) * qty
        except Exception:
            pass
        try:
            pool._atm_H = float(getattr(pool, "_atm_H", 0.0)) + float(
                chem.formation_energy(cid)) * qty
        except Exception:
            pass
        pool.U[cell] = float(pool.U[cell]) + heat
        return True
    # merge
    for s in range(pool.K):
        if int(pool.pool_cid[cell, s]) == cid and float(pool.pool_qty[cell, s]) > 0:
            pool.pool_qty[cell, s] = float(pool.pool_qty[cell, s]) + qty
            pool.U_lump[cell, s] = float(pool.U_lump[cell, s]) + heat
            return True
    for s in range(pool.K):
        if int(pool.pool_cid[cell, s]) < 0 or not float(pool.pool_qty[cell, s]) > 0:
            # reclaim residual heat of the recycled slot to the cell
            try:
                pool.U[cell] = float(pool.U[cell]) + float(pool.U_lump[cell, s])
            except Exception:
                pass
            pool.pool_cid[cell, s] = cid
            pool.pool_qty[cell, s] = float(qty)
            pool.U_lump[cell, s] = float(heat)
            return True
    # full: evict lowest mass x stability
    scores = []
    for s in range(pool.K):
        c = int(pool.pool_cid[cell, s])
        q = float(pool.pool_qty[cell, s])
        try:
            sc = pool._evict_score(c, q)
        except Exception:
            sc = float("inf")
        scores.append(sc)
    victim = int(min(range(pool.K), key=lambda s: scores[s]))
    vcid = int(pool.pool_cid[cell, victim])
    vqty = float(pool.pool_qty[cell, victim])
    try:
        vheat = float(pool.U_lump[cell, victim])
    except Exception:
        vheat = 0.0
    try:
        vmass = vqty * float(chem.mass(vcid))
    except Exception:
        vmass = vqty
    moved = False
    try:
        nbs = pool.sim.eco.neighbors[cell]
    except Exception:
        nbs = []
    for nb in list(nbs):
        nb = int(nb)
        for s in range(pool.K):
            if int(pool.pool_cid[nb, s]) == vcid:
                pool.pool_qty[nb, s] = float(pool.pool_qty[nb, s]) + vqty
                try:
                    pool.U_lump[nb, s] = float(pool.U_lump[nb, s]) + vheat
                except Exception:
                    pass
                moved = True
                break
        if moved:
            break
    if not moved:
        # mineralize victim into eco.stock (same solar-work gate as put)
        if getattr(pool, "formation", False):
            try:
                H = float(chem.formation_energy(int(vcid)))
            except Exception:
                H = 0.0
            dH = -H * float(vqty)
            paid = 0.0
            if dH > 0:
                try:
                    paid = pool.sim.eco._pay_solar(int(cell), max(0.0, dH))
                except Exception:
                    paid = 0.0
                if paid < dH - 1e-12:
                    # defer: incoming product waits in eco overflow; its heat
                    # stays in the cell body. Refund the partial solar draw:
                    # no work was done.
                    try:
                        if getattr(pool.sim.eco, "_solar_budget", None) is not None:
                            pool.sim.eco._solar_budget[int(cell)] = float(
                                pool.sim.eco._solar_budget[int(cell)]) + float(paid)
                    except Exception:
                        pass
                    try:
                        key = (int(cell), int(cid))
                        pool.sim.eco.overflow[key] = float(
                            pool.sim.eco.overflow.get(key, 0.0)) + float(qty)
                    except Exception:
                        pass
                    pool.U[cell] = float(pool.U[cell]) + heat
                    return False
            if dH < 0:
                try:
                    pool.sim.eco._formation_export += -dH
                except Exception:
                    pass
        try:
            counts = pool._counts(vcid)
            pool.sim.eco.stock[cell] = (
                pool.sim.eco.stock[cell].astype(float) + counts.astype(float) * vqty
            ).astype(pool.sim.eco.stock.dtype)
        except Exception:
            pass
        try:
            pool.mineralized_mass += vmass
        except Exception:
            pass
        # dissolved victim stays in the cell: its heat moves to the cell.
        pool.U[cell] = float(pool.U[cell]) + vheat
    try:
        pool.merged_mass += vmass
        pool.evictions += 1
        pool.evicted_mass += vmass
        pool.last_evicted_cid = vcid
        pool.last_evicted_qty = vqty
    except Exception:
        pass
    pool.pool_cid[cell, victim] = cid
    pool.pool_qty[cell, victim] = float(qty)
    pool.U_lump[cell, victim] = float(heat)
    return True


def step(pool, cell: int) -> dict:
    """Run one tick of unified kinetics in ``cell``. Returns stats dict."""
    chem = pool.sim.chem
    if getattr(chem, "barrier", "legacy") != "bonds":
        warnings.warn(
            "kinetics unified is meant for Chem(barrier='bonds'); "
            "Ea follows chem.barrier (%r)" % (getattr(chem, "barrier", "legacy"),),
            UserWarning,
            stacklevel=2,
        )
    cell = int(cell)
    pool._ensure_U_lump()
    # cell temperature for the atmospheric fallback
    try:
        Cc = float(pool._C[cell])
        Tc = float(pool.U[cell]) / Cc if Cc > 0 else 1.0
    except Exception:
        Tc = float(pool.T_cell[cell]) if pool.T_cell[cell] > 0 else 1.0
    # present lumps
    lump_qty: dict[int, float] = {}
    for s in range(pool.K):
        c = int(pool.pool_cid[cell, s])
        q = float(pool.pool_qty[cell, s])
        if c >= 0 and q > 0:
            lump_qty[c] = lump_qty.get(c, 0.0) + q
    ox = int(pool.ox_cid)
    species = sorted(set(lump_qty.keys()) | {ox})
    # drop bond-less species except ox (free atoms never exchange)
    filt = []
    for c in species:
        if c == ox:
            filt.append(c)
            continue
        try:
            _, bonds = chem.graph(int(c))
        except Exception:
            continue
        if bonds:
            filt.append(c)
    species = filt
    # clear stale exchange cache if barrier mode changed (chem cache key has
    # no barrier component and this file may not edit chem.py)
    try:
        if getattr(pool, "_kinetics_barrier", None) != getattr(chem, "barrier", "legacy"):
            try:
                if hasattr(chem, "_exchange_cache"):
                    chem._exchange_cache.clear()
            except Exception:
                pass
            pool._kinetics_barrier = getattr(chem, "barrier", "legacy")
    except Exception:
        pass
    net_released = 0.0
    consumed_mass = 0.0
    n_rxn = 0
    # cache per-cid formation energies / masses / counts
    Hc: dict[int, float] = {}
    Mc: dict[int, float] = {}
    Nc: dict[int, float] = {}

    def H(cid):
        cid = int(cid)
        v = Hc.get(cid)
        if v is None:
            v = Hc[cid] = float(chem.formation_energy(cid))
        return v

    def M(cid):
        cid = int(cid)
        v = Mc.get(cid)
        if v is None:
            try:
                v = Mc[cid] = float(chem.mass(cid))
            except Exception:
                v = Mc[cid] = 1.0
        return v

    def N(cid):
        cid = int(cid)
        v = Nc.get(cid)
        if v is None:
            v = Nc[cid] = float(_natoms(pool, cid))
        return v

    def lump_T_C(cid):
        Utot = 0.0
        Ctot = 0.0
        for s in _lump_slots(pool, cell, cid):
            q = float(pool.pool_qty[cell, s])
            nat = N(cid)
            C = 3.0 * float(K_B) * nat * q
            Utot += float(pool.U_lump[cell, s])
            Ctot += C
        if Ctot <= 0:
            return None, 0.0
        return Utot / Ctot, Ctot

    for ia in range(len(species)):
        for ib in range(ia, len(species)):
            a = int(species[ia])
            b = int(species[ib])
            try:
                rxns = chem.exchange_reactions(a, b)
            except Exception:
                continue
            for rxn in rxns:
                consumes = dict(rxn.consumes)
                produces = dict(rxn.produces)
                # every reactant must be present (ox = infinite atmosphere)
                ok = True
                has_lump = False
                for c in consumes:
                    c = int(c)
                    if c == ox:
                        continue
                    if lump_qty.get(c, 0.0) > 0:
                        has_lump = True
                    else:
                        ok = False
                        break
                if not ok or not has_lump:
                    continue
                # skip pure-atmosphere (no lump reactant consumed)
                # (has_lump already ensures at least one lump reactant)
                try:
                    Ea = float(rxn.barrier)
                except Exception:
                    continue
                # K2 guarantees Ea >= 0 for positive bond energies, but the
                # seeded world chemistry can yield a negative per-bond e and
                # hence a negative barrier. A negative barrier is unphysical
                # (it would give k > 1 and consume more than present); clamp
                # to zero so k <= 1 and extent never exceeds what is present.
                if not math.isfinite(Ea):
                    continue
                if Ea < 0.0:
                    Ea = 0.0
                # T_local: C-weighted mean of reacting lumps
                num = 0.0
                den = 0.0
                for c in consumes:
                    c = int(c)
                    if c == ox:
                        continue
                    T, C = lump_T_C(c)
                    if T is None:
                        num = None
                        break
                    num += C * float(T)
                    den += C
                if num is None or den <= 0:
                    continue
                Tloc = float(num / den) if den > 0 else Tc
                if not math.isfinite(Tloc) or Tloc <= 1e-12:
                    continue
                try:
                    k = math.exp(-Ea / Tloc)
                except OverflowError:
                    k = 0.0
                if not math.isfinite(k) or k <= 0:
                    continue
                # finite-reactant limit
                min_ratio = math.inf
                for c, nu in consumes.items():
                    c = int(c)
                    nu = float(nu)
                    if nu <= 0:
                        min_ratio = math.inf
                        break
                    if c == ox:
                        continue
                    min_ratio = min(min_ratio, lump_qty.get(c, 0.0) / nu)
                if not math.isfinite(min_ratio) or min_ratio <= 1e-12:
                    continue
                extent = float(k * min_ratio)
                # quantity guard: never consume more than present (also caps
                # the clamped-Ea-zero case to exactly the available mass).
                if extent > min_ratio:
                    extent = float(min_ratio)
                if extent <= 1e-12:
                    continue
                # heat feasibility for endothermic reactions
                try:
                    dH = sum(H(c) * float(q) for c, q in produces.items()) - sum(
                        H(c) * float(q) for c, q in consumes.items()
                    )
                except Exception:
                    continue
                # per-extent sensible available from reactants
                a_heat = 0.0
                ox_need_per = 0.0
                for c, nu in consumes.items():
                    c = int(c)
                    nu = float(nu)
                    if c == ox:
                        ox_need_per += 3.0 * float(K_B) * N(c) * nu
                    else:
                        T, _ = lump_T_C(c)
                        if T is None:
                            a_heat = None
                            break
                        a_heat += 3.0 * float(K_B) * N(c) * nu * float(T)
                if a_heat is None:
                    continue
                # ox heat comes from the cell at Tc
                a_heat_total_per = float(a_heat) + float(ox_need_per) * float(Tc)
                if dH > 0 and a_heat_total_per - dH < -1e-9:
                    continue
                # cell-heat guard for the ox share
                if ox_need_per > 0:
                    need_ox_heat = float(ox_need_per) * float(Tc) * extent
                    if need_ox_heat > float(pool.U[cell]) + 1e-9:
                        if float(ox_need_per) * float(Tc) <= 0:
                            continue
                        extent = float(pool.U[cell]) / (
                            float(ox_need_per) * float(Tc)
                        )
                        if extent <= 1e-12:
                            continue
                        need_ox_heat = float(ox_need_per) * float(Tc) * extent
                # consume lump reactants (across slots), collect heat
                Q_cons = 0.0
                consumed_here = 0.0
                # re-check qty after possible ox rescale: extent <= min_ratio still?
                # (ox rescale only shrinks)
                for c, nu in consumes.items():
                    c = int(c)
                    if c == ox:
                        continue
                    need = float(nu) * extent
                    if need > lump_qty.get(c, 0.0) + 1e-9:
                        need = max(0.0, lump_qty.get(c, 0.0))
                        # shrink extent to fit (float drift)
                        if float(nu) > 0:
                            extent = min(extent, lump_qty.get(c, 0.0) / float(nu))
                            need = float(nu) * extent
                    rem_need = need
                    for s in _lump_slots(pool, cell, c):
                        if rem_need <= 0:
                            break
                        qslot = float(pool.pool_qty[cell, s])
                        if qslot <= 0:
                            continue
                        take = min(qslot, rem_need)
                        if qslot > 0 and take > 0:
                            Q_cons += float(pool.U_lump[cell, s]) * (take / qslot)
                            pool.U_lump[cell, s] = float(pool.U_lump[cell, s]) * (
                                (qslot - take) / qslot
                            )
                            pool.pool_qty[cell, s] = float(qslot - take)
                            if float(pool.pool_qty[cell, s]) <= 1e-9:
                                pool.pool_qty[cell, s] = 0.0
                                pool.pool_cid[cell, s] = -1
                                # residual heat rounding -> cell
                                try:
                                    res = float(pool.U_lump[cell, s])
                                except Exception:
                                    res = 0.0
                                if res != 0.0:
                                    pool.U[cell] = float(pool.U[cell]) + res
                                    pool.U_lump[cell, s] = 0.0
                        rem_need -= take
                    lump_qty[c] = max(0.0, lump_qty.get(c, 0.0) - need)
                    consumed_here += M(c) * need
                # consume ox from the atmosphere balances + take its heat
                Q_ox = 0.0
                if ox in consumes:
                    need_ox = float(consumes[ox]) * extent
                    try:
                        pool._atm_atoms = pool._atm_atoms - pool._counts(ox) * need_ox
                    except Exception:
                        pass
                    try:
                        pool._atm_H = float(getattr(pool, "_atm_H", 0.0)) - H(ox) * need_ox
                    except Exception:
                        pass
                    Q_ox = float(ox_need_per) * float(Tc) * 1.0 * 1.0
                    # ox_need_per is per-extent C; heat = C*T
                    Q_ox = float(ox_need_per) * float(Tc) * extent / max(
                        1.0, 1.0
                    )
                    # recompute exactly:
                    Q_ox = 3.0 * float(K_B) * N(ox) * need_ox * float(Tc)
                    pool.U[cell] = float(pool.U[cell]) - Q_ox
                released = -float(dH) * extent
                total_in = float(Q_cons) + float(Q_ox) + float(released)
                if not math.isfinite(total_in) or total_in < -1e-9:
                    continue
                if total_in < 0:
                    total_in = 0.0
                # product heat capacities
                Cs = {}
                W = 0.0
                for c, q in produces.items():
                    c = int(c)
                    qp = float(q) * extent
                    Cp = 3.0 * float(K_B) * N(c) * qp
                    Cs[c] = Cs.get(c, 0.0) + Cp
                    W += Cp
                if W <= 0:
                    pool.U[cell] = float(pool.U[cell]) + total_in
                else:
                    for c, q in produces.items():
                        c = int(c)
                        qp = float(q) * extent
                        Cp = 3.0 * float(K_B) * N(c) * qp
                        share = total_in * (Cp / W) if W > 0 else 0.0
                        _kinetic_add(pool, cell, c, qp, share)
                # resync present-quantity map with the actual slots: product
                # insertion may have evicted a victim (moved/mineralized), so
                # the cached totals would otherwise double-count it.
                lump_qty.clear()
                for s in range(pool.K):
                    c = int(pool.pool_cid[cell, s])
                    q = float(pool.pool_qty[cell, s])
                    if c >= 0 and q > 0:
                        lump_qty[c] = lump_qty.get(c, 0.0) + q
                net_released += float(released)
                consumed_mass += float(consumed_here)
                n_rxn += 1
    # refresh derived temperature
    try:
        if pool._composition_active():
            pool._refresh_C()
        else:
            pool._sync_T_from_U()
    except Exception:
        pass
    return dict(released=net_released, burned=consumed_mass, events=n_rxn)
