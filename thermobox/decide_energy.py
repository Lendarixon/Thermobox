"""Energy-based agent decider (task C2).

Value of each action = E_belief[discounted own-energy delta] - true energy cost,
from the agent's own memory and inventory only. Thompson sampling over the
posterior (sigma from m_conf) replaces legacy Gumbel noise.

NUMERIC LITERALS USED IN THIS FILE (lead-review rule):
| literal | class | one-line reason |
|---|---|---|
| _SIGMA0 = 1.0 | C | Thompson width (energy units) for a fully-uncertain belief: one basal-metabolism stake |
| _MEAL_Q = 8.0 | D | mirrors the resolution default intake batch (sim.py consume/harvest qty default 8) |
| _QTY_FLOOR = 0.01 | D | mirrors the legacy minimum harvest batch (sim.py _choose harvest qty) |
| _TINY = 1e-9 | D | division-by-zero guard, same role as the legacy 1e-9 floor |
| _V_FLOOR = -1e9 | D | numerical exclusion marker for infeasible actions (never wins argmax while IDLE=0 exists) |
| _MOVE_WORK = 0.1 | D | locomotion work coefficient actually charged by resolution (sim.py move 0.1*base_metab) |
| _INVEST_COST = 2.0 | D | study cost multiplier actually charged by resolution (sim.py invest 2*base_metab) |
| _EXPLORE_COST = 0.5 | D | exploration surcharge actually charged by resolution (sim.py explore 0.5*base_metab) |
| _SEIZE_BASE = 0.5 | D | nominal combat base charge mirrored from violence._cost |
| _SEIZE_PWR = 0.1 | D | nominal combat power charge rate mirrored from violence._cost |
| _EFF_CAP = 0.95 | D | assimilation ceiling mirrored from consume resolution |
| _EFF_SLOPE = 0.8 | D | assimilation trait slope mirrored from consume resolution |
| _EXPL_QTY = 2.0 | D | cargo gate mirrored from the legacy explore feasibility gate |
| _DEF_ADV = 1.3 | D | defender advantage mirrored from violence.defense |
| _HOME_BONUS = 0.25 | D | prepared-stance guard bonus mirrored from violence.defense |
| _PRICE_CONF = 0.55 | D | loot-report memory confidence, same value legacy writes |
| _VIS_Q = 4, _VIS_NOISE = 0.55/0.2/0.5 | P | same noisy cargo-silhouette sensor legacy uses (visual quantization + lognormal noise) |
| 255 (via genetics.trait) | P | uint8 genome depth; no literal is written here, trait() owns the mapping |
| gamma via genetics.trait(G_TIMEPREF) | P | existing genetic time-preference map (range 0.80..0.99); the single discount formula |
| sigma = _SIGMA0*base*(1-conf) | D | the one documented m_conf mapping, used for every belief action |
| -1/0/1 K_PLACE kind code | D | memory encoding contract (-1-kind), same as legacy |
| 4 compass dirs, Manhattan dist | D | von Neumann grid topology, same random-walk fallback as legacy |
| _TRADE_FRACS = (0.25, 0.5, 1.0) | D | barter quantity search grid over held amounts (q, r); a search grid, not a behavioural constant |
| max(1, dist), (1+x) factors, clip 0/1 | D | structural arithmetic (at least one travel step; neutral elements; probability bounds) |

Deliberately dropped (no replacement literals): hunger scaling, patch-abandonment
bonus, episode-memory boost, waste-scavenging branch, mineral-opportunism branch,
explicit risk-aversion penalty (risk enters only via Thompson variance), blind
harvest without a current-cell memory (zero believed exergy -> infeasible).
Open actions TELL/IMITATE/MATE are valued at minus their true cost (zero
marginal cost -> 0, chosen only on Thompson ties); INVEST/EXPLORE at minus
their charged cost; reproduction still flows through the fertility rule.
Pool heat/take/put and formation thermodynamics are out of scope (C3 / heat-capacity diag).

Task C3 (pool as ordinary candidates): layers may offer per-agent candidates
via Layer.action_candidates(i) -> [(key, info)] with info holding kind/cid /
qty / cost / cell (cost is the TRUE energy the layer charges, 0.0 when free).
Each candidate is scored with the SAME rule as the core actions, from the
agent's beliefs only: take = gamma * believed extractable exergy of the
sensed matter (same Xi = qty*yield*eff form as HARVEST, sensed qty from the
layer's observe_local sensing, never layer truth); put = minus the believed
exergy given up (0 when the agent believes the cargo worthless, negative when
valuable, so only worthless cargo ties IDLE); heat = gamma * believed burn
return of the sensed cell (believed fuel exergy from L2 + K_PROP memory plus
the witnessed-burn benefit K_CLASS memory the pool maintains, never fuel
tables) minus the true heat cost. Thompson sampling runs jointly over the 15
core actions and the candidates; when a candidate wins, the layer executes it
at decide time via execute_candidate(i, key) and the row returns A_IDLE (the
turn is spent; resolution does nothing else). No new numeric literals: qty
caps and heat_cost come from the layer payload; _MEAL_Q/_SIGMA0 reuse the core
mapping. Unsensed matter (take/heat cids absent from observe_local) is
skipped, so decisions cannot leak layer truth.
"""
import time

import numpy as np

from .contracts import (
    A_ACCEPT, A_CONSUME, A_EXPLORE, A_HARVEST, A_IDLE, A_IMITATE, A_INVEST,
    A_MATE, A_MOVE, A_OFFER, A_REACT, A_REST, A_SEIZE, A_STORE, A_TELL,
    G_ASSIM, G_CARRY, G_PERCEPT, G_STRENGTH, G_TIMEPREF,
    K_PLACE, K_PRICE, K_PROP, K_RECIPE, N_ACTIONS,
    P_ENERGY_YIELD, P_POWER,
)
from . import genetics
from . import knowledge
from .knowledge import DEFAULT_DECAY
from .opportunities import recipe_options

_SIGMA0 = 1.0
_MEAL_Q = 8.0
_QTY_FLOOR = 0.01
_TINY = 1e-9
_V_FLOOR = -1e9
_MOVE_WORK = 0.1
_INVEST_COST = 2.0
_EXPLORE_COST = 0.5
_SEIZE_BASE = 0.5
_SEIZE_PWR = 0.1
_EFF_CAP = 0.95
_EFF_SLOPE = 0.8
_EXPL_QTY = 2.0
_DEF_ADV = 1.3
_HOME_BONUS = 0.25
_PRICE_CONF = 0.55
_VIS_Q = 4
_VIS_NOISE = 0.55
_VIS_VIG = 0.2
_VIS_CORR = 0.5
_TRADE_FRACS = (0.25, 0.5, 1.0)


def _belief_yield(a, idx, kinds, subjects, values, confidence, chem, tick):
    """L2 prediction blended with the strongest remembered K_PROP (copy of legacy sensing)."""
    n = len(idx)
    ids = a["inv_cid"][idx]
    qty = a["inv_qty"][idx].astype(np.float64)
    safe = np.maximum(ids, 0)
    unique = np.unique(safe)
    feats = np.array([chem._features[int(c)] for c in unique])
    features = feats[np.searchsorted(unique, safe)]
    predicted = np.maximum(
        0, np.einsum("ni,nsi->ns", a["l2_w"][idx, P_ENERGY_YIELD], features)
        + a["l2_b"][idx, P_ENERGY_YIELD, None])
    inv_conf = np.zeros(ids.shape)
    yield_memory = (kinds == K_PROP) & (values[:, :, 0] == P_ENERGY_YIELD)
    for slot in range(ids.shape[1]):
        match = yield_memory & (subjects == ids[:, slot, None])
        weights = np.where(match, confidence, -1)
        best = weights.argmax(axis=1)
        rows = np.arange(n)
        conf = weights[rows, best]
        weight = np.maximum(0, conf)
        inv_conf[:, slot] = weight
        predicted[:, slot] = ((1 - weight) * predicted[:, slot]
                              + weight * np.maximum(0, values[rows, best, 1]))
    return ids, qty, predicted, inv_conf


def _pool_belief_yield(a, i, kinds_r, subjects_r, values_r, conf_r, cid,
                       feat, prior):
    """Believed energy yield per unit of one compound (task C3 scoring).

    Same blend as _belief_yield: L2 prediction over the structural feature
    row, blended with the strongest remembered K_PROP yield belief. No
    memory -> max(L2, prior), mirroring the SEIZE own-value optimism. Reads
    agent memory + the structural feature table only (never chem truth).
    Returns (yield, confidence)."""
    pred = float(np.maximum(
        0.0, np.dot(a["l2_w"][i, P_ENERGY_YIELD].astype(np.float64),
                    np.asarray(feat, dtype=np.float64))
        + float(a["l2_b"][i, P_ENERGY_YIELD])))
    match = ((kinds_r == K_PROP) & (subjects_r == int(cid))
             & (values_r[:, 0] == P_ENERGY_YIELD))
    if bool(np.any(match)):
        wts = np.where(match, conf_r, -1.0)
        b = int(np.argmax(wts))
        c = float(max(0.0, wts[b]))
        mem = float(max(0.0, values_r[b, 1]))
        return (1.0 - c) * pred + c * mem, c
    return max(pred, float(prior)), 0.0


def belief_unit_yield(a, i, cid, feat, tick):
    """Believed extractable exergy per unit of one compound for agent i.

    Same L2 + strongest-K_PROP blend as _belief_yield/_pool_belief_yield,
    from agent i's memory only (+ own prior fallback when nothing is
    remembered). feat is the structural feature row (the same table legacy
    sensing reads); never chem truth. Returns (yield, confidence). Used for
    the offerer's OFFER valuation here and for the partner's acceptance test
    at resolution (each side evaluated with its own beliefs)."""
    kinds_r = a["m_kind"][int(i)]
    subjects_r = a["m_subj"][int(i)]
    values_r = a["m_val"][int(i)]
    conf_r = (a["m_conf"][int(i)]
              * np.exp(-DEFAULT_DECAY
                       * np.maximum(0, tick - a["m_stamp"][int(i)]).astype(np.float64)))
    feat = np.asarray(feat, dtype=np.float64)
    pred = float(max(0.0,
                     np.dot(a["l2_w"][int(i), P_ENERGY_YIELD].astype(np.float64), feat)
                     + float(a["l2_b"][int(i), P_ENERGY_YIELD])))
    match = ((kinds_r == K_PROP) & (subjects_r == int(cid))
             & (values_r[:, 0] == P_ENERGY_YIELD))
    if bool(np.any(match)):
        wts = np.where(match, conf_r, -1.0)
        b = int(np.argmax(wts))
        c = float(max(0.0, wts[b]))
        mem = float(max(0.0, values_r[b, 1]))
        return (1.0 - c) * pred + c * mem, c
    prop = (kinds_r == K_PROP) & (values_r[:, 0] == P_ENERGY_YIELD)
    w = np.where(prop, conf_r, 0.0)
    sw = float(w.sum())
    if sw > 0:
        prior = float((w * np.maximum(0, values_r[:, 1])).sum() / max(sw, _TINY))
    else:
        prior = float(max(0.0, a["l2_b"][int(i), P_ENERGY_YIELD]))
    return max(pred, prior), 0.0


def _sense_trade_partners(a, i, *, members=None):
    """SOLE cross-agent inventory reader for energy-mode trade valuation.

    Returns {j: {cid: qty}} for alive same-cell agents j != i, read from
    j's inventory rows (the same rows legacy market._pair reads at
    resolution). Valuation code must never read another agent's inv_cid /
    inv_qty outside this function, so tests can monkeypatch inventory reads
    to raise elsewhere."""
    out = {}
    me = int(i)
    xi, yi = int(a["x"][me]), int(a["y"][me])
    if members is None:
        here = a["alive"] & (a["x"] == xi) & (a["y"] == yi)
        members = np.flatnonzero(here)
    for j in members:
        j = int(j)
        if j == me:
            continue
        got = {}
        for c, q in zip(a["inv_cid"][j].tolist(), a["inv_qty"][j].tolist()):
            if int(c) >= 0 and float(q) > 0:
                got[int(c)] = got.get(int(c), 0.0) + float(q)
        if got:
            out[j] = got
    return out


def plan_trade(a, i, gamma, eff, tick, chem, own, cellmates):
    """Best barter proposal for offerer i from its own beliefs.

    own: {cid: qty} the offerer holds. cellmates: sensed {j: {cid: qty}}
    from _sense_trade_partners. Xi(c, q) = q * believed-yield(c) * eff, the
    same believed exergy as HARVEST/CONSUME. Quantities q, r range over
    _TRADE_FRACS of min(held, _MEAL_Q): a search grid, not a behavioural
    constant. Maximises gamma*Xi(h, r) - Xi(g, q); feasible only with held
    goods and sensed partner goods. Among surplus-positive deals,
    proxy-acceptable ones (partner surplus > 0 under the offerer's own
    valuation as proxy for the partner's unknown beliefs) rank first. Note:
    a linear symmetric proxy with gamma < 1 can never pass when beliefs
    coincide, so the best-surplus deal is still proposed and the partner
    decides with its own (differing) beliefs at resolution.
    Returns (surplus, confidence, proposal) or None when no deal has
    surplus > 0."""
    cids = set(own) | {c for hold in cellmates.values() for c in hold}
    if not cids:
        return None
    yld, cfd = {}, {}
    for c in cids:
        try:
            feat = chem._features[int(c)]
        except Exception:
            continue
        y, cf = belief_unit_yield(a, int(i), int(c), feat, tick)
        yld[int(c)] = y
        cfd[int(c)] = cf
    best = None
    for j, hold in cellmates.items():
        for g, qh in own.items():
            yg = yld.get(g, 0.0)
            if not np.isfinite(yg) or qh <= 0:
                continue
            for h, sh in hold.items():
                if h == g or sh <= 0:
                    continue
                yh = yld.get(h, 0.0)
                if not np.isfinite(yh) or yh <= 0:
                    continue
                for fq in _TRADE_FRACS:
                    q = float(fq) * min(float(qh), _MEAL_Q)
                    if q <= _TINY:
                        continue
                    for fr in _TRADE_FRACS:
                        r = float(fr) * min(float(sh), _MEAL_Q)
                        if r <= _TINY:
                            continue
                        surplus = (float(gamma) * r * yh - q * yg) * float(eff)
                        if surplus <= 0:
                            continue
                        proxy = (float(gamma) * q * yg - r * yh) * float(eff)
                        key = (1 if proxy > 0 else 0, surplus)
                        if best is None or key > best[0]:
                            best = (key, dict(
                                give_cid=int(g), give_qty=float(q),
                                want_cid=int(h), want_qty=float(r),
                                target_id=int(a["id"][int(j)])))
    if best is None:
        return None
    prop = best[1]
    return best[0][1], float(cfd.get(prop["give_cid"], 0.0)), prop


def score_pool_row(sim, pool, i, gamma, eff, room, prior, kinds_r,
                   subjects_r, values_r, conf_r, energy):
    """Score one agent's pool candidates from beliefs only (task C3).

    Returns a list of (key, mu, sigma). Sensing comes solely from
    pool.observe_local; value beliefs from L2 + K_PROP memory (+ prior) and
    the pool's witnessed-burn K_CLASS benefit memory; costs from the layer
    payload. Take/heat candidates for cids the agent did not sense are
    skipped (no truth leak). Never reads pool truth arrays, fuel tables,
    burn marks, chem properties/exergy, or eco arrays."""
    scored = []
    try:
        cands = pool.action_candidates(int(i))
    except Exception:
        return scored
    if not cands:
        return scored
    try:
        obs = pool.observe_local(int(i))
    except Exception:
        return scored
    sensed = {}
    for c, q in obs.get("detected", []):
        sensed[int(c)] = sensed.get(int(c), 0.0) + float(q)
    base = float(sim.cfg.base_metab)
    for key, info in cands:
        try:
            kind = str(info.get("kind"))
            cid = int(info.get("cid", -1))
            qty = float(info.get("qty", 0.0))
            cost = float(info.get("cost", 0.0))
        except Exception:
            continue
        if not np.isfinite(qty) or not np.isfinite(cost):
            continue
        if float(energy) < cost or qty <= 0:
            continue
        if kind == "take":
            mq = float(sensed.get(cid, 0.0))
            if mq <= 0:
                continue
            try:
                feat = sim.chem._features[int(cid)]
            except Exception:
                continue
            y, c = _pool_belief_yield(a=sim.a, i=int(i), kinds_r=kinds_r,
                                      subjects_r=subjects_r, values_r=values_r,
                                      conf_r=conf_r, cid=cid, feat=feat,
                                      prior=float(prior))
            q = min(mq, max(0.0, float(room)), _MEAL_Q)
            mu = float(gamma) * q * y * float(eff) - cost
            scored.append((key, mu, _SIGMA0 * base * (1.0 - c)))
        elif kind == "put":
            try:
                feat = sim.chem._features[int(cid)]
            except Exception:
                continue
            y, c = _pool_belief_yield(a=sim.a, i=int(i), kinds_r=kinds_r,
                                      subjects_r=subjects_r, values_r=values_r,
                                      conf_r=conf_r, cid=cid, feat=feat,
                                      prior=float(prior))
            mu = -qty * y * float(eff) - cost
            scored.append((key, mu, _SIGMA0 * base * (1.0 - c)))
        elif kind == "heat":
            if not sensed:
                continue
            try:
                benefit_of = pool._benefit
            except Exception:
                benefit_of = None
            best = 0.0
            for c, mq in sensed.items():
                if not mq > 0:
                    continue
                try:
                    feat = sim.chem._features[int(c)]
                except Exception:
                    continue
                y, _ = _pool_belief_yield(a=sim.a, i=int(i), kinds_r=kinds_r,
                                          subjects_r=subjects_r,
                                          values_r=values_r, conf_r=conf_r,
                                          cid=int(c), feat=feat,
                                          prior=float(prior))
                try:
                    b = float(benefit_of(int(i), int(c))) if benefit_of else 0.0
                except Exception:
                    b = 0.0
                best = max(best, min(float(mq), _MEAL_Q)
                           * (y * float(eff) + max(0.0, b)))
            mu = float(gamma) * best - cost
            scored.append((key, mu, _SIGMA0 * base))
    return scored


def choose(sim, idx):
    """Drop-in replacement for Sim._choose with identical return structure."""
    if 'body' in sim.a:
        return choose_body(sim, idx)
    a, cfg = sim.a, sim.cfg
    idx = np.asarray(idx, dtype=np.intp).reshape(-1)
    n = len(idx)
    if not n:
        return {}
    started = time.perf_counter()
    base = float(cfg.base_metab)
    width = int(cfg.width)
    n_elem = int(cfg.n_elements)
    tick = int(sim.tick)

    gamma = np.array([genetics.trait(a["genome"][i], G_TIMEPREF) for i in idx])
    carry = np.array([genetics.trait(a["genome"][i], G_CARRY) for i in idx])
    assim = np.array([genetics.trait(a["genome"][i], G_ASSIM) for i in idx])
    radii = np.array([genetics.trait(a["genome"][i], G_PERCEPT) for i in idx],
                     dtype=np.float64)
    eff = np.minimum(_EFF_CAP, _EFF_SLOPE * assim)
    energy = a["energy"][idx].astype(np.float64)

    kinds = a["m_kind"][idx]
    subjects = a["m_subj"][idx]
    values = a["m_val"][idx]
    confidence = (a["m_conf"][idx]
                  * np.exp(-DEFAULT_DECAY
                           * np.maximum(0, tick - a["m_stamp"][idx]).astype(np.float64)))

    ids, qty, predicted, inv_conf = _belief_yield(
        a, idx, kinds, subjects, values, confidence, sim.chem, tick)

    # Prior for unknown compounds (lead review): the agent's own mean realized
    # return from K_PROP beliefs, else its live L2 bias (init 1.0 = optimistic).
    prop = (kinds == K_PROP) & (values[:, :, 0] == P_ENERGY_YIELD)
    wprop = np.where(prop, confidence, 0.0)
    sw = wprop.sum(axis=1)
    prior = np.where(sw > 0,
                     (wprop * np.maximum(0, values[:, :, 1])).sum(axis=1)
                     / np.maximum(sw, _TINY),
                     np.maximum(0, a["l2_b"][idx, P_ENERGY_YIELD].astype(np.float64)))

    # Believed food (edible homodimer) yield from L2 + strongest memory.
    feat_f = sim.chem._features[int(sim.food_cid)]
    plant = np.maximum(
        0, a["l2_w"][idx][:, P_ENERGY_YIELD] @ feat_f
        + a["l2_b"][idx, P_ENERGY_YIELD].astype(np.float64))
    fmatch = prop & (subjects == int(sim.food_cid))
    fw = np.where(fmatch, confidence, -1)
    fbest = fw.argmax(axis=1)
    fconf = np.maximum(0, fw[np.arange(n), fbest])
    plant_yield = ((1 - fconf) * plant
                   + fconf * np.maximum(0, values[np.arange(n), fbest, 1]))

    cells = a["y"][idx].astype(np.int32) * width + a["x"][idx].astype(np.int32)
    places = (kinds == K_PLACE) & (values[:, :, 0] < 0)
    richness = np.maximum(0, values[:, :, 1]).astype(np.float64) * confidence
    here = places & (subjects == cells[:, None])
    current = np.max(np.where(here, richness, 0.0), axis=1)
    current_slot = np.argmax(np.where(here, richness, -1.0), axis=1)
    has_here = here.any(axis=1)
    cur_conf = np.where(has_here, confidence[np.arange(n), current_slot], 0.0)
    harvest_kind = np.clip(
        -1 - values[np.arange(n), current_slot, 0], 0, 1).astype(int)
    px = subjects % width
    py = subjects // width
    dist = (np.abs(px - a["x"][idx, None].astype(np.int32))
            + np.abs(py - a["y"][idx, None].astype(np.int32))).astype(np.float64)
    future = np.where(places & (dist > 0) & (dist <= radii[:, None]),
                      richness * gamma[:, None] ** np.maximum(1.0, dist), -1.0)
    destination = future.argmax(axis=1)
    best_place = subjects[np.arange(n), destination]
    best_rich = np.maximum(0.0, future[np.arange(n), destination])
    has_dest = best_rich > 0
    dest_conf = np.where(has_dest, confidence[np.arange(n), destination], 0.0)
    room = np.maximum(0.0, carry - qty.sum(axis=1))

    mu = np.full((n, N_ACTIONS), _V_FLOOR)
    sigma = np.zeros((n, N_ACTIONS))
    conf_of = np.zeros((n, N_ACTIONS))

    # Zero-marginal-cost actions: 0 with full Thompson width (ties only).
    for act in (A_IDLE, A_REST, A_STORE, A_TELL, A_IMITATE, A_MATE):
        mu[:, act] = 0.0
        sigma[:, act] = _SIGMA0 * base

    # CONSUME: discounted one-step exergy of a meal batch minus no direct cost.
    edible = (ids >= n_elem) & (qty > 0)
    food_slot = (predicted * np.minimum(qty, _MEAL_Q)
                 * (ids >= n_elem)).argmax(axis=1)
    feas_cons = edible.any(axis=1)
    meal = np.minimum(qty[np.arange(n), food_slot], _MEAL_Q)
    mu[:, A_CONSUME] = np.where(
        feas_cons,
        meal * predicted[np.arange(n), food_slot] * eff, _V_FLOOR)
    conf_of[:, A_CONSUME] = np.where(
        feas_cons, inv_conf[np.arange(n), food_slot], 0.0)

    # HARVEST: discounted continuation value of remembered biomass on this cell.
    est = np.where(has_here,
                   np.maximum(0.0, values[np.arange(n), current_slot, 1]), 0.0)
    feas_harv = has_here & (room > 0)
    mu[:, A_HARVEST] = np.where(
        feas_harv,
        gamma * np.minimum(np.minimum(est, room), _MEAL_Q) * plant_yield * eff,
        _V_FLOOR)
    conf_of[:, A_HARVEST] = np.where(feas_harv, cur_conf, 0.0)

    # MOVE: discounted dest patch value minus current patch value minus work.
    dest_d = np.where(
        has_dest,
        (np.abs(best_place % width - a["x"][idx].astype(np.int32))
         + np.abs(best_place // width - a["y"][idx].astype(np.int32))).astype(np.float64),
        0.0)
    v_dest = (gamma * np.minimum(np.minimum(best_rich, room), _MEAL_Q)
              * plant_yield * eff)
    v_curr = (gamma * np.minimum(np.minimum(current, room), _MEAL_Q)
              * plant_yield * eff)
    mu[:, A_MOVE] = (gamma ** dest_d) * v_dest - v_curr - _MOVE_WORK * base
    conf_of[:, A_MOVE] = dest_conf

    # REACT: discounted net from remembered feasible recipes (cost inside net).
    from . import inventory as inv
    recipe_choices = {}
    for row in np.flatnonzero((kinds == K_RECIPE).any(axis=1)):
        i = int(idx[row])
        cargo = inv.contents(a, i)
        _, _, feasible = recipe_options(a, i, sim.chem, sim.reactions, tick, cargo)
        if feasible:
            recipe_choices[row] = max(feasible, key=lambda item: item[1])
    feas_react = np.zeros(n, dtype=bool)
    for row, (_, net) in recipe_choices.items():
        feas_react[row] = True
        mu[row, A_REACT] = gamma[row] * net
    # conf stays 0 -> full width (recipe uncertainty unresolved by one mapping).

    # OFFER/ACCEPT: one-action barter valued by the offerer's own believed
    # exergy surplus gamma*Xi(h, r) - Xi(g, q) (same Xi as HARVEST/CONSUME),
    # Thompson-sampled like the other belief actions. The true cost of
    # acting is zero beyond the basal metabolism common to every action
    # (IDLE = 0), so mu is the raw surplus. A_ACCEPT is valued identically:
    # accepting mirrors offering, and no separate ACCEPT choice is required
    # for a trade at resolution.
    trade_mu = np.full(n, _V_FLOOR)
    trade_sig = np.zeros(n)
    proposals = {}
    for row in np.flatnonzero(qty.sum(axis=1) > 0):
        i = int(idx[row])
        own = {int(c): float(q) for c, q in zip(ids[row].tolist(), qty[row].tolist())
               if int(c) >= 0 and float(q) > 0}
        if not own:
            continue
        mates = _sense_trade_partners(a, i)
        if not mates:
            continue
        plan = plan_trade(a, i, float(gamma[row]), float(eff[row]), tick,
                          sim.chem, own, mates)
        if plan is None:
            continue
        surplus, cfd, prop = plan
        proposals[row] = prop
        trade_mu[row] = surplus
        trade_sig[row] = _SIGMA0 * base * (1.0 - cfd)
    mu[:, A_OFFER] = trade_mu
    sigma[:, A_OFFER] = np.where(trade_mu > _V_FLOOR / 2, trade_sig, 0.0)
    mu[:, A_ACCEPT] = trade_mu
    sigma[:, A_ACCEPT] = np.where(trade_mu > _V_FLOOR / 2, trade_sig, 0.0)

    # Open paid actions at minus their true charged cost (deterministic).
    feas_invest = feas_cons & (energy >= _INVEST_COST * base)
    mu[:, A_INVEST] = np.where(feas_invest, -_INVEST_COST * base, _V_FLOOR)
    feas_expl = (qty.sum(axis=1) >= _EXPL_QTY) & (energy >= _EXPLORE_COST * base)
    mu[:, A_EXPLORE] = np.where(feas_expl, -_EXPLORE_COST * base, _V_FLOOR)

    # SEIZE: same cell-mate sensing as legacy, L2-based power, Bradley-Terry win
    # odds, loot from silhouette times own believed unit value, sunk nominal cost.
    victims = np.full(n, -1, dtype=np.int32)
    silhouettes = np.zeros(n)
    owe_write = {}
    present = np.flatnonzero(a["alive"])
    if present.size:
        locations = a["y"][present].astype(np.int32) * width + a["x"][present].astype(np.int32)
        order = np.argsort(locations, kind="stable")
        members = present[order]
        counts = np.bincount(locations, minlength=int(sim.eco.n_cells))
        offsets = np.r_[0, np.cumsum(counts)]
        ranks = np.empty(len(a["alive"]), dtype=int)
        ranks[members] = np.arange(len(members))
        available = counts[cells] - 1
        rows = np.flatnonzero(available > 0)
        if rows.size:
            picks = (offsets[cells[rows]]
                     + (sim.rng.random(len(rows)) * available[rows]).astype(int))
            picks += picks >= ranks[idx[rows]]
            jj = members[picks]
            same = a["id"][jj] != a["id"][idx[rows]]
            rows, jj = rows[same], jj[same]
            victims[rows] = jj
            own_value = np.maximum(prior[rows],
                                   np.max(predicted[rows], axis=1))
            sil = (_VIS_Q * np.ceil(a["inv_qty"][jj].sum(axis=1) / _VIS_Q))
            vis_sd = _VIS_NOISE - _VIS_VIG * genetics.vigilance(a["genome"][idx[rows]])
            silhouettes[rows] = sil * sim.rng.lognormal(
                -_VIS_CORR * vis_sd ** 2, vis_sd)
            loot_hat = (np.minimum(room[rows], silhouettes[rows]) * own_value)
            strength = np.array([genetics.trait(a["genome"][int(i)], G_STRENGTH)
                                 for i in idx[rows]])
            power_est = np.maximum(
                0, np.einsum("ni,nsi->ns",
                             a["l2_w"][idx[rows]][:, P_POWER, :],
                             _belief_features(sim, ids[rows]))
                + a["l2_b"][idx[rows]][:, P_POWER, None])
            power = strength * (1 + np.max(
                power_est * (qty[rows] > 0), axis=1))
            vstrength = np.array([genetics.trait(a["genome"][int(j)], G_STRENGTH)
                                  for j in jj])
            home = (a["last_action"][jj] == A_STORE).astype(np.float64)
            guard = _DEF_ADV * (vstrength + _HOME_BONUS * home)
            prob = power / np.maximum(power + guard, _TINY)
            nom = _SEIZE_BASE * base + _SEIZE_PWR * power
            feas_seize = room[rows] > 0
            mu[rows, A_SEIZE] = np.where(
                feas_seize,
                prob * gamma[rows] * eff[rows] * loot_hat - nom, _V_FLOOR)
            for k, (r, j, lv) in enumerate(zip(rows.tolist(), jj.tolist(),
                                               (prob * loot_hat).tolist())):
                if bool(feas_seize[k]):
                    owe_write[int(r)] = (int(j), float(lv))
    # sigma for belief actions from the single m_conf mapping.
    for act in (A_CONSUME, A_HARVEST, A_MOVE, A_REACT, A_SEIZE):
        sigma[:, act] = np.where(mu[:, act] > _V_FLOOR / 2,
                                 _SIGMA0 * base * (1 - conf_of[:, act]), 0.0)

    # Thompson sampling with the sim RNG (replaces legacy Gumbel noise).
    samples = sim.rng.normal(mu, np.maximum(sigma, 0.0))
    samples = np.where(mu <= _V_FLOOR / 2, _V_FLOOR, samples)
    acts = np.argmax(samples, axis=1)
    best_core = samples.max(axis=1)

    # Pool candidates (task C3): scored from beliefs only, sampled jointly
    # with the core actions. A winning candidate executes now (turn spent)
    # and the row returns A_IDLE so resolution does nothing else.
    pool_win = {}
    try:
        pool_layers = [l for l in getattr(sim, "layers", [])
                       if hasattr(l, "action_candidates")
                       and hasattr(l, "execute_candidate")]
    except Exception:
        pool_layers = []
    if pool_layers and n:
        for row in range(n):
            irow = int(idx[row])
            for pool in pool_layers:
                scored = score_pool_row(
                    sim, pool, irow, float(gamma[row]), float(eff[row]),
                    float(room[row]), float(prior[row]), kinds[row],
                    subjects[row], values[row], confidence[row],
                    float(energy[row]))
                if not scored:
                    continue
                csamp = sim.rng.normal(
                    np.array([m for _, m, _ in scored]),
                    np.maximum(np.array([s for _, _, s in scored]), 0.0))
                j = int(np.argmax(csamp))
                if float(csamp[j]) > float(best_core[row]):
                    try:
                        pool.execute_candidate(irow, scored[j][0])
                    except Exception:
                        continue
                    pool_win[row] = scored[j][0]
                    best_core[row] = float(csamp[j])
                    break

    actions = {}
    for row, i in enumerate(idx):
        if row in pool_win:
            actions[int(i)] = dict(act=A_IDLE)
            continue
        act = int(acts[row])
        d = dict(act=act)
        if act == A_MOVE:
            target = int(best_place[row])
            dx = int(np.sign(target % width - int(a["x"][i])))
            dy = int(np.sign(target // width - int(a["y"][i])))
            if best_rich[row] <= current[row] or not (dx or dy):
                dx, dy = ((1, 0), (-1, 0), (0, 1), (0, -1))[int(sim.rng.integers(4))]
            elif dx and dy:
                dy = 0
            d["dir"] = (dx, dy)
        elif act == A_CONSUME:
            d.update(cid=int(ids[row, food_slot[row]]),
                     qty=min(_MEAL_Q, float(qty[row, food_slot[row]])))
        elif act in (A_OFFER, A_ACCEPT) and row in proposals:
            p = proposals[row]
            d.update(give_cid=p["give_cid"], give_qty=p["give_qty"],
                     want_cid=p["want_cid"], want_qty=p["want_qty"],
                     target_id=p["target_id"])
        elif act == A_REACT and row in recipe_choices:
            d["reaction"] = recipe_choices[row][0]
        elif act == A_INVEST:
            d["cid"] = int(ids[row, food_slot[row]])
        elif act == A_HARVEST:
            d["target"] = ("bio", int(harvest_kind[row]))
            d["qty"] = max(_QTY_FLOOR, min(_MEAL_Q, est[row]))
        elif act == A_SEIZE and row in owe_write:
            j, lv = owe_write[row]
            d["target_id"] = int(a["id"][j])
            knowledge.mem_write(a, int(i), K_PRICE, d["target_id"],
                                (lv, 0, 0), _PRICE_CONF, tick,
                                src=int(a["id"][i]))
        actions[int(i)] = d
    sim.decisions_total += n
    sim.decision_seconds += time.perf_counter() - started
    return actions


def _belief_features(sim, ids_batch):
    """Structural feature rows for the ids in one batch (same table legacy reads)."""
    safe = np.maximum(ids_batch, 0)
    uniq = np.unique(safe)
    table = np.array([sim.chem._features[int(c)] for c in uniq])
    return table[np.searchsorted(uniq, safe)]


class BodySnapshot:
    """Frozen own beliefs/physiology. Evaluation reads no world or chemistry.

    Environmental input columns contain only remembered current-cell elements,
    required by the finite-stock formation prerequisite. A recipe's categorical
    structure is consulted only when this organism remembers that recipe id.
    """
    def __init__(self, a, i, cfg, tick, recipes, mass, k_syn, step_work, move_work, period):
        from .body import body_status, replacement_prices
        self.i, self.E = int(i), int(cfg.n_elements)
        self.gamma = float(genetics.trait(a['genome'][i], G_TIMEPREF))
        self.mass, self.k_syn = mass.copy(), float(k_syn)
        self.deficit, self.phi, self.limiting = body_status(a['body'][i], a['body_birth'][i])
        self.energy = float(a['energy'][i])
        self.demand = float(step_work) if step_work > 0 else (
            cfg.base_metab * (0.7 + 0.6 * float(a['genome'][i, 10]) / 255)
            + float(genetics.gene_cost(a['genome'][i:i+1])[0]))
        self.period, self.move_work = int(period), float(move_work)
        self.room = max(0., genetics.trait(a['genome'][i], G_CARRY) - float(a['inv_qty'][i].sum()))
        self.cell = int(a['y'][i]) * cfg.width + int(a['x'][i])
        self.x, self.y, self.width = int(a['x'][i]), int(a['y'][i]), cfg.width
        self.birth = a['body_birth'][i].copy()
        self.places = []
        for s in np.flatnonzero(a['m_kind'][i] == K_PLACE):
            subject = int(a['m_subj'][i, s])
            cell, resource = divmod(subject, self.E + 2)
            conf = float(a['m_conf'][i, s]) * np.exp(-DEFAULT_DECAY * max(0, tick-int(a['m_stamp'][i, s])))
            if not 0 <= cell < cfg.width * cfg.height:
                continue
            cid, q = int(a['m_val'][i, s, 0]), max(0., float(a['m_val'][i, s, 1]))
            distance = abs(cell % cfg.width - self.x) + abs(cell // cfg.width - self.y)
            self.places.append((cell, resource, cid, q * conf, conf, distance))
        self.routes = []
        witnessed = set()
        for s in np.flatnonzero(a['body_m_cid'][i] >= 0):
            cid = int(a['body_m_cid'][i, s])
            conf = float(a['body_m_conf'][i, s]) * np.exp(-DEFAULT_DECAY * max(0, tick-int(a['body_m_stamp'][i, s])))
            rid = int(a['body_m_recipe'][i,s])
            if conf > 0 and 0 <= rid < len(recipes) and recipes[rid]['cid'] == cid:
                r = recipes[rid]
                self.routes.append(dict(key=(2, rid), cid=cid, n=float(r['n']), atoms=r['atoms'].copy(),
                                        co=r['co'][:self.E].copy(), net=float(a['body_m_net'][i,s])*r['n']*conf,
                                        work=max(0.,float(a['body_m_work'][i,s])*r['n']), conf=conf,
                                        action=dict(body_recipe=rid)))
                witnessed.add(rid)
            elif rid >= 0:
                continue  # absent/expired route evidence is not atomization evidence
            elif cid < self.E:
                atoms = np.zeros(len(mass)); atoms[cid] = 1
                self.routes.append(dict(key=(0, cid), cid=cid, n=1., atoms=atoms,
                                        net=0., work=0., co=np.zeros(self.E), conf=1., action=dict(route='nutrient')))
            elif conf > 0:
                self.routes.append(dict(key=(1, cid), cid=cid, n=1., atoms=a['body_m_atoms'][i, s].astype(np.float64),
                                        net=float(a['body_m_net'][i, s]) * conf,
                                        work=float(a['body_m_work'][i, s]), co=np.zeros(self.E), conf=conf,
                                        action=dict(route='nutrient')))
        for s in np.flatnonzero(a['m_kind'][i] == K_RECIPE):
            raw = float(a['m_val'][i, s, 0])
            if not np.isfinite(raw) or not raw.is_integer() or not 0 <= raw < len(recipes):
                continue
            rid = int(raw); r = recipes[rid]
            if rid in witnessed:
                continue
            conf = float(a['m_conf'][i, s]) * np.exp(-DEFAULT_DECAY * max(0, tick-int(a['m_stamp'][i, s])))
            if conf > 0:
                self.routes.append(dict(key=(2, rid), cid=int(r['cid']), n=float(r['n']), atoms=r['atoms'].copy(),
                                        co=r['co'][:self.E].copy(), net=float(a['m_val'][i, s, 1]) * conf,
                                        work=max(0., float(a['m_val'][i, s, 2])), conf=conf,
                                        action=dict(body_recipe=rid)))
        self.routes.sort(key=lambda r: r['key'])
        # All procurement estimates are remembered/sensed, never cap/stock truth.
        expense, supply = [], []
        for cell, resource, cid, amount, conf, distance in self.places:
            for route in self.routes:
                if route['cid'] != cid or amount <= 0:
                    continue
                q = min(amount / route['n'], _MEAL_Q / route['n'])
                useful = (route['atoms'] > 0) & (self.deficit > 0)
                if useful.any():
                    q = min(q, float(np.max(self.deficit[useful] / route['atoms'][useful])))
                if (route['co'] > 0).any():
                    remembered = np.zeros(self.E)
                    for pc, pr, _, pq, _, _ in self.places:
                        if pc == cell and pr >= 2:
                            remembered[pr-2] = pq
                    pos = route['co'] > 0
                    q = min(q, float(np.min(remembered[pos] / route['co'][pos])))
                if q <= 0:
                    continue
                atoms = np.minimum(self.deficit, q * route['atoms']) * route['conf']
                assembly = self.k_syn * float(atoms @ self.mass)
                cost = (distance * self.move_work + self.demand * self.period * (distance + 2)
                        + assembly - q * route['net'])
                expense.append(max(0., cost)); supply.append(atoms)
        atoms = np.array(supply).reshape((-1, len(mass)))
        self.prices, self.known = replacement_prices(np.array(expense), atoms)
        self.environment = np.zeros(self.E)
        for cell, resource, cid, amount, conf, distance in self.places:
            if cell == self.cell and resource >= 2:
                self.environment[resource-2] = amount
        self.cids = sorted({r['cid'] for r in self.routes})
        self.columns = {cid: k for k, cid in enumerate(self.cids)}
        k, g = len(self.routes), len(self.cids)
        self.consumes = np.zeros((k, g + self.E))
        for j, r in enumerate(self.routes):
            self.consumes[j, self.columns[r['cid']]] = r['n']
            self.consumes[j, g:] = r['co']
        self.delivered = np.array([r['atoms'] for r in self.routes]).reshape((k, len(mass)))
        self.net = np.array([r['net'] for r in self.routes])
        self.upfront = np.array([r['work'] for r in self.routes])
        self.cache = {}

    def value(self, cargo, *, energy=None, deficit=None, environment=None):
        from .body import processing_value_trusted as processing_value
        stock = np.concatenate((np.array([cargo.get(c, 0.) for c in self.cids], dtype=np.float64),
                                self.environment if environment is None else np.asarray(environment, dtype=np.float64)))
        cached = energy is None and deficit is None and environment is None
        if cached:
            key = tuple(stock)
            if key in self.cache:
                return self.cache[key]
        value = processing_value(stock, self.consumes, self.delivered, self.net, self.upfront,
                                 self.deficit if deficit is None else deficit, self.prices,
                                 self.energy if energy is None else energy, self.mass, self.k_syn, self.gamma)
        if cached:
            self.cache[key] = value
        return value

    def environment_at(self, cell):
        elements = np.zeros(self.E)
        for pc, resource, _, q, _, _ in self.places:
            if pc == cell and resource >= 2:
                elements[resource-2] = q
        return elements

    def exchange(self, cargo, give, q, get, r, before=None):
        from .body import exchange_surplus
        if cargo.get(give, 0.) < q or q < 0 or r < 0:
            return -np.inf
        after = dict(cargo)
        after[give] = max(0., after.get(give, 0.) - q)
        after[get] = after.get(get, 0.) + r
        return exchange_surplus(self.value(cargo) if before is None else before, self.value(after))


def body_snapshot(sim, i):
    return BodySnapshot(sim.a, int(i), sim.cfg, sim.tick, getattr(sim, 'body_recipes', []),
                        sim.body_mass, sim.body_k_syn, sim.body_step_work[i], sim.body_move_work[i], sim.decide_period)


def plan_trade_body(snapshot, own, cellmates, ids):
    """Rank by own finite surplus only; partner cargo is the sole shared sense."""
    before, best = snapshot.value(own), None
    useful = {r['cid'] for r in snapshot.routes if r['net'] > 0 or
              np.any((r['atoms'] > 0) & (snapshot.deficit > 0) & (snapshot.prices > 0))}
    for j, hold in sorted(cellmates.items()):
        for g, qh in sorted(own.items()):
            for h, sh in sorted(hold.items()):
                if h == g or h not in useful:
                    continue
                for fq in _TRADE_FRACS:
                    q = fq * min(qh, _MEAL_Q)
                    for fr in _TRADE_FRACS:
                        r = fr * min(sh, _MEAL_Q)
                        if r - q > snapshot.room:
                            continue
                        surplus = snapshot.exchange(own, g, q, h, r, before)
                        if surplus > 0 and (best is None or surplus > best[0]):
                            best = surplus, 1., dict(give_cid=g, give_qty=q, want_cid=h,
                                                    want_qty=r, target_id=int(ids[j]))
    return best


def choose_body(sim, idx):
    """Same finite portfolio comparison for meals, acquisition and barter."""
    from . import inventory as inv
    from .body import outcome_value, extent_limit
    started, actions = time.perf_counter(), {}
    alive = np.flatnonzero(sim.a['alive'])
    cells = sim.a['y'][alive].astype(int) * sim.cfg.width + sim.a['x'][alive]
    order = np.argsort(cells, kind='stable')
    sorted_cells = cells[order]
    bounds = np.r_[0, np.flatnonzero(np.diff(sorted_cells)) + 1, len(alive)]
    groups = {int(sorted_cells[left]): alive[order[left:right]] for left, right in zip(bounds[:-1],bounds[1:]) if left < right}
    for ii in idx:
        i, a = int(ii), sim.a
        snap = body_snapshot(sim, i)
        cargo = inv.contents(a, i)
        before = snap.value(cargo)
        candidates = [(0., _SIGMA0 * sim.cfg.base_metab, dict(act=A_IDLE))]
        # Known consume routes: immediate joint outcome + remaining portfolio,
        # against exactly the same delayed no-action portfolio.
        for route in snap.routes:
            have = cargo.get(route['cid'], 0.)
            if have <= 0:
                continue
            q = min(have, _MEAL_Q) / route['n']
            if (route['co'] > 0).any():
                pos = route['co'] > 0
                q = min(q, float(np.min(snap.environment[pos] / route['co'][pos])))
            positive = (route['atoms'] > 0) & (snap.deficit > 0)
            if positive.any():
                q = min(q, float(np.min(snap.deficit[positive] / route['atoms'][positive])))
            kept = np.minimum(snap.deficit, q * route['atoms'])
            work = q * route['work'] + snap.k_syn * float(kept @ snap.mass)
            if work > snap.energy and work > 0:
                q *= snap.energy / work
                kept = np.minimum(snap.deficit, q * route['atoms'])
            if q <= 0:
                continue
            net = q * route['net'] - snap.k_syn * float(kept @ snap.mass)
            left = dict(cargo); left[route['cid']] -= q * route['n']
            immediate = outcome_value(net, kept, snap.deficit, snap.prices, snap.gamma, 0)
            mu = immediate + snap.gamma * (snap.value(left, energy=max(0., snap.energy + net),
                                                      deficit=np.maximum(0, snap.deficit - kept),
                                                      environment=np.maximum(0, snap.environment-q*route['co'])) - before)
            candidates.append((mu, _SIGMA0 * sim.cfg.base_metab * (1-route['conf']),
                               dict(act=A_CONSUME, cid=route['cid'], qty=q*route['n'], **route['action'])))
        # Unknown compounds get uncertainty, not an invented nutritional yield.
        known = {r['cid'] for r in snap.routes}
        for cid, q in sorted(cargo.items()):
            if cid not in known:
                candidates.append((0., _SIGMA0 * sim.cfg.base_metab,
                                   dict(act=A_CONSUME, cid=cid, qty=min(q, _MEAL_Q))))
        for cell, resource, cid, amount, conf, distance in snap.places:
            q = min(amount, snap.room, _MEAL_Q)
            if q <= 0:
                continue
            obtained = dict(cargo); obtained[cid] = obtained.get(cid, 0.) + q * snap.phi
            environment = snap.environment_at(cell)
            gain = snap.value(obtained,environment=environment) - snap.value(cargo,environment=environment)
            if distance == 0:
                target = ('bio', resource) if resource < 2 else ('elem', resource-2)
                candidates.append((snap.gamma * gain, _SIGMA0*sim.cfg.base_metab*(1-conf),
                                   dict(act=A_HARVEST, target=target, qty=q)))
            else:
                dx, dy = int(np.sign(cell % snap.width - snap.x)), int(np.sign(cell // snap.width - snap.y))
                if dx and dy:
                    dy = 0
                mu = snap.gamma ** (distance + 1) * gain - distance * snap.move_work
                candidates.append((mu, _SIGMA0*sim.cfg.base_metab*(1-conf), dict(act=A_MOVE, dir=(dx, dy))))
        sensed = getattr(sim, 'body_seen_waste', {}).get(i, (0, []))
        if sensed[0] == sim.tick:
            for cid, amount in sensed[1]:
                q = min(amount, snap.room, _MEAL_Q)
                if q > 0:
                    obtained = dict(cargo); obtained[cid] = obtained.get(cid, 0.) + q * snap.phi
                    candidates.append((snap.gamma * (snap.value(obtained) - before), _SIGMA0*sim.cfg.base_metab,
                                       dict(act=A_HARVEST, target=('waste', cid), qty=q)))
        mates = _sense_trade_partners(a, i, members=groups.get(snap.cell, [])) if cargo else {}
        if mates:
            sim.body_encounters += len(mates)
            plan = plan_trade_body(snap, cargo, mates, a['id'])
            if plan is not None:
                candidates.append((plan[0], 0., dict(act=A_OFFER, **plan[2])))
            else:
                sim.body_rejections['no_positive_own_offer'] = sim.body_rejections.get('no_positive_own_offer', 0) + 1
        elif cargo:
            sim.body_rejections['no_sensed_partner_cargo'] = sim.body_rejections.get('no_sensed_partner_cargo', 0) + 1
        # Existing uncertainty-driven exploration remains possible with no
        # known destination; locomotion work is witnessed, never terrain truth.
        direction = ((1,0),(-1,0),(0,1),(0,-1))[int(sim.rng.integers(4))]
        candidates.append((-snap.move_work, _SIGMA0*sim.cfg.base_metab, dict(act=A_MOVE, dir=direction)))
        means = np.array([c[0] for c in candidates]); sigma = np.array([c[1] for c in candidates])
        winner = int(np.argmax(sim.rng.normal(means, sigma)))
        actions[i] = candidates[winner][2]
    seconds = time.perf_counter() - started
    sim.decisions_total += len(idx); sim.decision_seconds += seconds
    if len(idx):
        sim.body_decision_times.append(seconds / len(idx))
    return actions
