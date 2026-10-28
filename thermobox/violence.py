"""Local combat and conservative spoilage, using only caller-owned randomness.

With no home field in the shared layout, A_STORE is the home/prepared stance.
Carry capacity is quantity (4..20), not mass. Death drops remain the caller's
responsibility: emit result['drop'] in the combat cell exactly once.
"""
from .contracts import *
from . import inventory as inv
from . import knowledge
from .genetics import vigilance


def _strength(a, i):
    return 0.5 + 1.5 * float(a["genome"][i, G_STRENGTH]) / 255.0


def _carry(a, i):
    return 4.0 + 16.0 * float(a["genome"][i, G_CARRY]) / 255.0


def combat_power(a, i, chem):
    """Strength times one plus the best weapon's power and 0.25*hardness."""
    best = 0.0
    for cid, qty in inv.contents(a, i).items():
        if qty > 0:
            p = chem.properties(cid)
            best = max(best, max(0.0, float(p[P_POWER]))
                       + 0.25 * max(0.0, float(p[P_HARDNESS])))
    return _strength(a, i) * (1.0 + best)


def defense(a, i, chem):
    """Best armor plus strength, with 0.25 home bonus and 1.3 defender factor."""
    armor = max((max(0.0, float(chem.properties(c)[P_DEFENSE]))
                 for c, q in inv.contents(a, i).items() if q > 0), default=0.0)
    home = 0.25 if a["last_action"][i] == A_STORE else 0.0
    return 1.3 * (_strength(a, i) + armor + home)


def _win_probability(power, guard):
    # Symmetric scale keeps the defender advantage meaningful at every strength.
    scale = max(0.5, 0.5 * (power + guard))
    return float(1.0 / (1.0 + np.exp(np.clip((guard - power) / scale, -60, 60))))


def perceived_loot_value(a, att, vic, chem, rng=None, tick=0, know=knowledge):
    """Estimate loot without reading the victim's inventory.

    A K_PRICE report keyed by victim id has val[0] = believed total loot value.
    In its absence use a conservative prior of one. Confidence blends reports
    with that prior. Optional lognormal visibility noise uses the passed RNG.
    """
    found, val, conf = know.mem_read(a, att, K_PRICE, int(a["id"][vic]), tick)
    value = 1.0
    if found:
        value += float(np.clip(conf, 0, 1)) * (max(0.0, float(val[0])) - value)
    if rng is not None:
        value *= float(rng.lognormal(-0.5 * 0.35 ** 2, 0.35))
    return value


def _cost(a, att, chem, base_metab=1.0):
    return 0.5 * max(0.0, float(base_metab)) + 0.1 * combat_power(a, att, chem)


def expected_gain(a, att, vic, chem, tick=0):
    """Belief-based prospective loot minus nominal combat energy cost.

    Gear is publicly visible for power estimation; hidden cargo never enters
    the loot estimate. No random draws or state changes occur in this helper.
    The default base metabolism is one, since this API has no cfg argument.
    """
    if att == vic or not a["alive"][att] or not a["alive"][vic]:
        return 0.0
    room = max(0.0, _carry(a, att) - float(a["inv_qty"][att].sum()))
    value = perceived_loot_value(a, att, vic, chem, tick=tick)
    detection = 0.25 + 0.75 * vigilance(a['genome'][vic])
    guard = defense(a, vic, chem) * (0.9 + 0.2 * detection)
    probability = _win_probability(combat_power(a, att, chem), guard)
    return probability * min(room, 0.5 * value) - _cost(a, att, chem)


def _drop_inventory(a, i):
    drop = {}
    for cid, qty in zip(a["inv_cid"][i], a["inv_qty"][i]):
        if cid >= 0 and qty > 0:
            drop[int(cid)] = drop.get(int(cid), 0.0) + float(qty)
    a["inv_cid"][i] = -1
    a["inv_qty"][i] = 0
    a["inv_age"][i] = 0
    return drop


def seize(a, att, vic, tick, rng, chem, know, cfg):
    """Resolve one local attack, charging available energy even on failure.

    Invalid (self, dead, or nonlocal) attempts do nothing. A living attacker
    pays min(available, nominal cost); insufficient energy yields 'exhausted'.
    Damage is bounded; additional fatality chances are 0.8% for the attacker
    and 5% for a defeated victim. Health reaching zero is always fatal.
    Loot and drop map compound ids to quantities; energy_cost is actual debit.
    """
    result = dict(outcome="invalid", loot={}, drop={}, att_dead=False,
                  vic_dead=False, energy_cost=0.0)
    if (att == vic or not a["alive"][att] or not a["alive"][vic]
            or a["x"][att] != a["x"][vic] or a["y"][att] != a["y"][vic]):
        return result
    nominal = _cost(a, att, chem, cfg.base_metab)
    before = max(0.0, float(a["energy"][att]))
    a["energy"][att] = max(0.0, before - nominal)
    result["energy_cost"] = before - float(a["energy"][att])
    if before < nominal:
        result["outcome"] = "exhausted"
        return result

    perceived = perceived_loot_value(a, att, vic, chem, rng, tick, know)
    result["perceived_loot_value"] = perceived
    power, guard = combat_power(a, att, chem), defense(a, vic, chem)
    detected = rng.random() < 0.25 + 0.75 * vigilance(a['genome'][vic])
    result['detected'] = bool(detected)
    guard *= 1.1 if detected else 0.9
    # Add centered observational noise before the Bernoulli contest.
    visibility_noise = 0.08 * (1.2 - 0.4 * vigilance(a['genome'][att]))
    noisy_power = max(0.0, power + float(rng.normal(0, visibility_noise * (power + guard))))
    won = rng.random() < _win_probability(noisy_power, guard)
    result["outcome"] = "success" if won else "repelled"
    a["attacked_by"][vic] = a["id"][att]
    know.mem_write(a, vic, K_DANGER, int(a["id"][att]), (1, 0, 0), 1, tick)
    found, val, conf = know.mem_read(a, att, K_TRUST, int(a["id"][vic]), tick)
    trust = float(val[0]) if found else 0.5
    know.mem_write(a, att, K_TRUST, int(a["id"][vic]),
                   (max(0.0, trust - 0.25), 0, 0), 1, tick)

    if won:
        fraction = 0.15 + 0.35 * perceived / (1.0 + perceived)
        room = max(0.0, _carry(a, att) - float(a["inv_qty"][att].sum()))
        for slot in rng.permutation(INV_SLOTS):
            cid = int(a["inv_cid"][vic, slot])
            qty = float(a["inv_qty"][vic, slot])
            if cid < 0 or qty <= 0 or room <= 0:
                continue
            # Check storage before removing: a full inventory cannot destroy loot.
            if not (np.any(a["inv_cid"][att] == cid) or np.any(a["inv_cid"][att] < 0)):
                continue
            age = float(a["inv_age"][vic, slot])
            moved = inv.remove(a, vic, cid, min(qty * fraction, room))
            stored = inv.add(a, att, cid, moved, age)
            if stored < moved:
                inv.add(a, vic, cid, moved - stored, age)
            if stored > 0:
                result["loot"][cid] = result["loot"].get(cid, 0.0) + stored
                room -= stored

    for idx, damage in ((att, rng.uniform(0.01, 0.07) if won else rng.uniform(0.04, 0.18)),
                        (vic, rng.uniform(0.04, 0.22) if won else rng.uniform(0.01, 0.06))):
        a["health"][idx] = max(0.0, float(a["health"][idx]) - damage)
    att_dead = a["health"][att] <= 0 or rng.random() < 0.008
    vic_dead = a["health"][vic] <= 0 or (won and rng.random() < 0.05)
    for idx, dead, key, killer in ((att, att_dead, "att_dead", vic),
                                    (vic, vic_dead, "vic_dead", att)):
        if dead:
            a["alive"][idx] = False
            a["health"][idx] = 0
            a["kills"][killer] += 1
            result[key] = True
            for cid, qty in _drop_inventory(a, idx).items():
                result["drop"][cid] = result["drop"].get(cid, 0.0) + qty
    return result


def spoil(a, idx, dt, chem):
    """Return {cid: wasted_quantity} and remove exactly that stored quantity.

    First-order entropy rate = 0.01/(0.1 + max(0, stability)) per tick.
    Compounds retain their ids in the waste stream, conserving element mass.
    idx may be one agent, an index sequence, or a population boolean mask.
    """
    if not np.isfinite(dt) or dt < 0:
        raise ValueError("dt must be finite and nonnegative")
    waste = {}
    if dt == 0:
        return waste
    indices = np.asarray(idx)
    if indices.dtype == np.bool_:
        indices = np.flatnonzero(indices)
    for i in np.unique(indices.astype(np.intp).reshape(-1)):
        for slot in range(INV_SLOTS):
            cid, qty = int(a["inv_cid"][i, slot]), float(a["inv_qty"][i, slot])
            if cid < 0 or qty <= 0:
                continue
            stability = max(0.0, float(chem.properties(cid)[P_STABILITY]))
            remaining = qty * np.exp(-float(dt) * 0.01 / (0.1 + stability))
            a["inv_qty"][i, slot] = remaining if remaining > 1e-9 else 0
            lost = qty - float(a["inv_qty"][i, slot])
            waste[cid] = waste.get(cid, 0.0) + lost
            if a["inv_qty"][i, slot] == 0:
                a["inv_cid"][i, slot] = -1
                a["inv_age"][i, slot] = 0
            else:
                a["inv_age"][i, slot] += dt
    return waste
