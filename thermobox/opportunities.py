"""Instrumental values from personally held recipe beliefs, never truth heads.

The recipe book only resolves a remembered categorical id to a graph rewrite.
Costs are noisy measurements stored in K_RECIPE, not thermodynamic queries.
"""
import math
from .contracts import *
from .knowledge import njit


@njit(cache=True)
def _remembered_yield(i,cid,tick,kinds,subjects,values,confidence,stamps):
    best,observed = 0.,0.
    for s in range(MEM_SLOTS):
        if kinds[i,s]!=K_PROP or subjects[i,s]!=cid or values[i,s,0]!=P_ENERGY_YIELD:
            continue
        conf = float(confidence[i,s])*math.exp(-.002*max(0,tick-int(stamps[i,s])))
        if conf>best:
            best,observed = conf,max(0.,float(values[i,s,1]))
    return best,observed


def believed_yield(a, i, cid, chem, tick):
    feature_table = getattr(chem,'_features',None)
    feature = feature_table[cid] if feature_table is not None else chem.features(cid)
    value = max(0.,float(a['l2_w'][i,P_ENERGY_YIELD] @ feature+a['l2_b'][i,P_ENERGY_YIELD]))
    best,observed = _remembered_yield(int(i),int(cid),int(tick),a['m_kind'],a['m_subj'],
        a['m_val'],a['m_conf'],a['m_stamp'])
    return (1-best)*value+best*observed if best else value


def recipe_options(a, i, chem, recipes, tick, cargo):
    """Return input option values, reserved batches, and feasible recipe ids."""
    options, reserves, feasible = {}, {}, []
    for s in np.flatnonzero(a['m_kind'][i] == K_RECIPE):
        rid_float = float(a['m_val'][i,s,0])
        if not np.isfinite(rid_float) or not rid_float.is_integer() or not 0 <= rid_float < len(recipes):
            continue  # Invalid hearsay is not permission to read another recipe.
        conf = float(a['m_conf'][i,s]) * math.exp(-.002 * max(0, tick-int(a['m_stamp'][i,s])))
        if conf < .05:
            continue
        rid = int(rid_float)
        r = recipes[rid]
        gain = sum(believed_yield(a,i,c,chem,tick)*q for c,q in r.produces.items())
        cost = max(0., float(a['m_val'][i,s,2]))
        # Curiosity is an existing individual preference. Larger unfamiliar
        # feature changes have option value even before a reliable yield model.
        learn = float(a['genome'][i,G_LEARN])/255
        novelty = max(len(chem.graph(c)[0]) for c in r.produces)
        value = conf * (.9 * gain + learn * novelty - cost)
        if value <= 0:
            continue
        possible = all(cargo.get(c,0) >= .1*q for c,q in r.consumes.items())
        if possible:
            inputs = sum(believed_yield(a,i,c,chem,tick)*q for c,q in r.consumes.items())
            feasible.append((rid, value-inputs))
        for c,q in r.consumes.items():
            other = sum(believed_yield(a,i,k,chem,tick)*n for k,n in r.consumes.items() if k != c)
            option = max(0., (value - other)/q)
            options[c] = max(options.get(c,0.), option)
            # Keep up to one batch; urgent hunger can still use the reserve.
            if option > 0:
                reserves[c] = max(reserves.get(c,0.), float(q))
        for c in r.catalysts:
            options[c] = max(options.get(c,0.), conf * .5 * cost)
            reserves[c] = max(reserves.get(c,0.), .1)
    return options, reserves, feasible
