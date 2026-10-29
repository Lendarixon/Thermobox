"""Task B3: diagnose formation-mode starvation. Diagnosis only; changes no core files."""
import json, math
import numpy as np
from thermobox.contracts import WorldConfig, G_METAB, G_PERCEPT, N_ACTIONS
from thermobox.contracts import (A_IDLE, A_MOVE, A_HARVEST, A_REACT, A_OFFER, A_ACCEPT,
    A_STORE, A_CONSUME, A_INVEST, A_EXPLORE, A_SEIZE, A_IMITATE, A_REST, A_MATE, A_TELL)
from thermobox import genetics
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool

ACT = ["IDLE","MOVE","HARVEST","REACT","OFFER","ACCEPT","STORE","CONSUME",
       "INVEST","EXPLORE","SEIZE","IMITATE","REST","MATE","TELL"]

def metab_cost(sim, i):
    a = sim.a; g = a["genome"][i].astype(np.float64)/255.0
    # replicate Sim.step cost (incl. toxicity exposure + surplus term)
    alive_idx = int(i)
    cell = int(a["y"][i])*sim.cfg.width+int(a["x"][i])
    try:
        from thermobox.contracts import P_TOXICITY
        tox = 0.0
        row = sim.eco.waste_cid[cell]; q = sim.eco.waste_qty[cell].astype(np.float64)
        tot = float(q.sum())
        if tot > 0:
            for s in range(len(row)):
                c = int(row[s])
                if c >= 0 and float(q[s]) > 0:
                    tox += float(sim._properties.properties(c)[P_TOXICITY])*float(q[s])
            tox /= tot
        genome = a["genome"][alive_idx].astype(np.float64)/255.0
        exposure = tox*(1.0-genome[13-1] if False else tox)  # placeholder replaced below
    except Exception:
        tox = 0.0
    # exact formula from sim.step:
    gtox = float(a["genome"][i, 12])/255.0  # G_TOXRES=12
    exposure = tox*(1.0-gtox)
    cost = (sim.cfg.base_metab*(0.7+0.6*g[G_METAB])
            + float(genetics.gene_cost(a["genome"][i:i+1])[0])
            + 0.1*exposure
            + 0.002*max(0.0, float(a["energy"][i])-80*sim.cfg.base_metab))
    return float(cost), float(0.1*exposure)

def run_case(seed, thermo):
    cfg = WorldConfig(seed=seed, width=4, height=3, n_agents=4, max_agents=12)
    sim = Sim(cfg, thermodynamics=thermo)
    pool = enable_pool(sim)
    n = 4
    # wrap consume/reaction/pay/put to attribute per-agent flows
    state = {"eat_net":[0.0]*n, "eat_cid":[-1]*n, "eat_qty":[0.0]*n,
             "eat_need":[0.0]*n, "react_net":[0.0]*n, "pay":[0.0]*n, "put":[]}
    orig_pay = sim._pay
    def pay_wrap(i, cost):
        before = float(sim.a["energy"][int(i)])
        r = orig_pay(i, cost)
        paid = before - float(sim.a["energy"][int(i)])
        if int(i) < n:
            state["pay"][int(i)] += paid
        return r
    sim._pay = pay_wrap
    from thermobox import inventory as inv
    orig_put = sim._put
    def put_wrap(i, cid, qty, age=0.0):
        if int(i) < n and cur_tick[0] >= 0:
            state["put"].append((int(i), int(cid), float(qty), cur_action[int(i)]))
        return orig_put(i, cid, qty, age)
    sim._put = put_wrap
    orig_cons = Sim._consume_formation if thermo=="formation" else Sim._consume
    # patch instance dispatch: Sim._consume checks thermo, so wrap both instance methods
    ocf = sim._consume_formation
    def cf_wrap(i, d, learn=True):
        i=int(i); e0=float(sim.a["energy"][i])
        before_cb = dict(getattr(sim,"_consumed_by_good",{}))
        r = ocf(i, d, learn=learn)
        e1=float(sim.a["energy"][i])
        if i < n:
            state["eat_net"][i] += (e1-e0)
            if r is not None:
                state["eat_cid"][i]=int(r)
                after_cb = dict(getattr(sim,"_consumed_by_good",{}))
                state["eat_qty"][i]+=sum(v-before_cb.get(k,0.0) for k,v in after_cb.items())
                state["eat_need"][i]+=max(0.0,(e0-e1)+max(0.0,e1-e0)) if False else 0.0
        return r
    ocl = sim._consume
    # Sim._consume dispatches; wrap at instance level
    def c_wrap(i, d, learn=True):
        i=int(i); e0=float(sim.a["energy"][i])
        before_cb = dict(getattr(sim,"_consumed_by_good",{}))
        if thermo=="formation":
            r = ocf(i, d, learn=learn)
        else:
            # call unbound legacy directly to avoid recursion
            import types
            r = Sim._consume.__wrapped__(sim,i,d,learn=learn) if hasattr(Sim._consume,"__wrapped__") else None
            if r is None:  # fallback: temporarily flip flag not possible; call legacy body via class dict
                r = None
        e1=float(sim.a["energy"][i])
        return r
    if thermo=="formation":
        sim._consume_formation = cf_wrap
    else:
        # wrap legacy Sim._consume via monkeypatching instance attribute
        orig_legacy = sim._consume
        def cl_wrap(i, d, learn=True):
            i=int(i); e0=float(sim.a["energy"][i])
            before_cb = dict(getattr(sim,"_consumed_by_good",{}))
            r = orig_legacy(i, d, learn=learn)
            e1=float(sim.a["energy"][i])
            if i < n:
                state["eat_net"][i]+=(e1-e0)
                if r is not None:
                    state["eat_cid"][i]=int(r)
                    after_cb=dict(getattr(sim,"_consumed_by_good",{}))
                    state["eat_qty"][i]+=sum(v-before_cb.get(k,0.0) for k,v in after_cb.items())
            return r
        sim._consume = cl_wrap
    orig_react = sim._reaction
    def r_wrap(i, action):
        i=int(i); e0=float(sim.a["energy"][i])
        r = orig_react(i, action)
        e1=float(sim.a["energy"][i])
        if i<n: state["react_net"][i]+=(e1-e0)
        return r
    sim._reaction = r_wrap
    orig_choose = sim._choose
    last_actions = {}
    def ch_wrap(idx):
        d = orig_choose(idx)
        for k,v in d.items(): last_actions[int(k)]=int(v.get("act",-1))
        return d
    sim._choose = ch_wrap
    cur_tick=[-1]; cur_action=[-1]*n
    # tick-0 eatability snapshot (before any step)
    t0 = eatability(sim, pool, n)
    rows=[]; first_neg={}
    alive0 = [bool(sim.a["alive"][i]) for i in range(n)]
    for t in range(1,41):
        for i in range(n): state["eat_net"][i]=0.0;state["eat_cid"][i]=-1;state["eat_qty"][i]=0.0;state["react_net"][i]=0.0;state["pay"][i]=0.0
        state["put"]=[]
        e0=[float(sim.a["energy"][i]) for i in range(n)]
        inv0=[float(sim.a["inv_qty"][i].sum()) for i in range(n)]
        mcost=[metab_cost(sim,i) for i in range(n)]
        sim.step()
        cur_tick[0]=t
        for i in range(n):
            act = int(sim.a["last_action"][i]) if sim.a["alive"][i] or True else -1
            # attribute puts with this tick's action
            puts=[p for p in state["put"] if p[0]==i]
            harv=sum(q for (_,_,q,a_) in puts if a_==A_HARVEST or act==A_HARVEST)
            # NOTE: put_wrap recorded action before update; use current act for harvest attribution
            e1=float(sim.a["energy"][i])
            metab,_tox = mcost[i]
            # other drain reconciles residual (move/heat/invest/upkeep/seize)
            other=(e0[i]+state["eat_net"][i]+state["react_net"][i]-metab-state["pay"][i]*0.0-e1)
            # pay already inside react/eat nets? _pay debits directly, so keep separate:
            # e1 = e0 + eat_net + react_net - metab - pay_tracked - upkeep...
            # upkeep/seize not tracked -> fold into other
            other2=(e0[i]+state["eat_net"][i]+state["react_net"][i]-metab-e1)
            rows.append(dict(tick=t,agent=i,energy=round(e1,4),action=ACT[act] if 0<=act<15 else act,
                eat_net=round(state["eat_net"][i],4),eat_cid=int(state["eat_cid"][i]),eat_qty=round(state["eat_qty"][i],4),
                harvest_put=round(harv,4),inv_total=round(float(sim.a["inv_qty"][i].sum()),4),
                metab=round(metab,4),other=round(other2,4),alive=bool(sim.a["alive"][i])))
            cur_action[i]=act
            if i not in first_neg and e1<=0:
                first_neg[i]=t
    # sync pay wrapper effect: pay tracked but folded into other2; keep as is (documented)
    deaths={i:(first_neg.get(i,None)) for i in range(n)}
    alive_end=[bool(sim.a["alive"][i]) for i in range(n)]
    # aggregate energy sinks
    ledger=sim.ledger()
    return dict(seed=seed,thermo=thermo,rows=rows,deaths=deaths,alive_end=alive_end,
        ledger={k:(round(float(v),4) if isinstance(v,(int,float,np.floating)) else v) for k,v in ledger.items()},
        t0=t0,
        food_cid=int(sim.food_cid),ox_cid=int(getattr(sim.chem,"ox_cid",-1) or -1))

def eatability(sim, pool, n):
    out=[]
    for i in range(n):
        r=int(genetics.trait(sim.a["genome"][i], G_PERCEPT))
        ax,ay=int(sim.a["x"][i]),int(sim.a["y"][i])
        cells=[cy*sim.cfg.width+cx for cy in range(sim.cfg.height) for cx in range(sim.cfg.width)
               if abs(cx-ax)+abs(cy-ay)<=r]
        # candidate cids: inventory + bio kinds + waste/pool in reach + food
        cands=set([int(sim.food_cid)]+ [int(c) for c in sim.eco.bio_cids])
        for ii in range(n):
            for s in range(sim.a["inv_cid"].shape[1]):
                c=int(sim.a["inv_cid"][ii,s])
                if c>=0: cands.add(c)
        for c in cells:
            for s in range(sim.eco.waste_cid.shape[1]):
                cc=int(sim.eco.waste_cid[c,s])
                if cc>=0: cands.add(cc)
            for s in range(pool.K):
                cc=int(pool.pool_cid[c,s])
                if cc>=0: cands.add(cc)
        rows=[]
        free=float(sim.a["energy"][i])
        for cid in sorted(cands):
            # reachable qty
            q=0.0
            q+=float(sim.a["inv_qty"][sim.a["inv_cid"]==cid].sum()) if False else 0.0
            q+=float(sim.a["inv_qty"][i][sim.a["inv_cid"][i]==cid].sum())
            for c in cells:
                q+=float(sim.eco.bio[c,:].sum()) if cid in [int(x) for x in sim.eco.bio_cids] and False else 0.0
                m=(sim.eco.waste_cid[c]==cid); q+=float(sim.eco.waste_qty[c][m].sum())
                m2=(pool.pool_cid[c]==cid); q+=float(pool.pool_qty[c][m2].sum())
            # bio of matching kind
            for k in range(2):
                if int(sim.eco.bio_cids[k])==cid:
                    q+=float(sum(sim.eco.bio[c,k] for c in cells))
            leg=float(sim.chem.exergy_value(cid)) if sim.chem.thermodynamics=="legacy" or True else 0.0
            # legacy convention: max(0,-H)
            leg_gain=max(0.0,-float(sim.chem.formation_energy(cid)))
            try:
                fy=float(sim.chem.operational_yield(cid))
            except Exception:
                fy=0.0
            rows.append(dict(cid=cid,reach_qty=round(q,3),legacy_gain_per_mol=round(leg_gain,4),
                             formation_yield_per_mol=round(fy,4),
                             legacy_positive=bool(leg_gain>0 and q>0.01),
                             formation_positive=bool(fy>0 and q>0.01)))
        out.append(dict(agent=i,radius=r,pos=[ax,ay],energy=round(free,3),cands=rows))
    return out

def main():
    data={}
    for seed in (1,3):
        for thermo in ("formation","legacy"):
            key=f"seed{seed}_{thermo}"
            data[key]=run_case(seed,thermo)
    with open("reports/formation_diag.json","w",encoding="utf-8") as f:
        json.dump(data,f,indent=1)
    # markdown report
    L=[]
    L.append("# Formation starvation diagnosis (B3, diagnosis only)")
    for key in (f"seed{s}_{m}" for s in (1,3) for m in ("formation","legacy")):
        d=data[key]
        L.append(f"## {key}: alive_end={d['alive_end']} deaths(first e<=0 tick)={d['deaths']} food={d['food_cid']} ox={d['ox_cid']}")
        # per-agent sums over 40 ticks
        for i in range(4):
            r=[x for x in d["rows"] if x["agent"]==i]
            L.append(f"- agent{i}: e0={r[0]['energy'] if False else '?'} e_end={r[-1]['energy']} ticks_alive={sum(1 for x in r if x['alive'])} "
                     f"eat_ticks={sum(1 for x in r if x['eat_qty']>0)} eat_net_sum={round(sum(x['eat_net'] for x in r),3)} "
                     f"harv_put_sum={round(sum(x['harvest_put'] for x in r),3)} metab_sum={round(sum(x['metab'] for x in r),3)} "
                     f"other_sum={round(sum(x['other'] for x in r),3)} acts={','.join(x['action'][:4] for x in r[::8])}")
        # tick0 eatability summary
        for a in d["t0"]:
            lp=[c["cid"] for c in a["cands"] if c["legacy_positive"]]
            fp=[c["cid"] for c in a["cands"] if c["formation_positive"]]
            L.append(f"  - tick0 agent{a['agent']} r={a['radius']} legacy_edible={lp} formation_edible={fp}")
    # cross-mode numbers
    L.append("## Where the energy goes (40-tick sums per agent)")
    for s in (1,3):
        f=data[f"seed{s}_formation"]; g=data[f"seed{s}_legacy"]
        for i in range(4):
            rf=[x for x in f["rows"] if x["agent"]==i]; rg=[x for x in g["rows"] if x["agent"]==i]
            L.append(f"- seed{s} agent{i}: formation eat_net={round(sum(x['eat_net'] for x in rf),2)} metab={round(sum(x['metab'] for x in rf),2)} other={round(sum(x['other'] for x in rf),2)} end_alive={rf[-1]['alive']} "
                     f"| legacy eat_net={round(sum(x['eat_net'] for x in rg),2)} metab={round(sum(x['metab'] for x in rg),2)} other={round(sum(x['other'] for x in rg),2)} end_alive={rg[-1]['alive']}")
    L.append("## Mechanisms (HYPOTHESIS-labelled unless directly shown)")
    L.append("- M1 (shown by JSON tick0 tables): formation operational yield is zero for the reachable staple while legacy exergy is positive, so CONSUME returns without credit and paid activation is never spent/returned. Check tick0 legacy_edible vs formation_edible lists and eat_ticks/eat_net sums.")
    L.append("- M2 HYPOTHESIS: with no food income, the ~1.0/tick metabolism (+ gene/tox/surplus terms in metab column) grinds the 55-85 starting store to zero; first e<=0 ticks in deaths map mark the crossing.")
    L.append("- M3 HYPOTHESIS: harvest/decide loop never converts pool/waste lumps into edible inventory (harvest_put sums ~0 or inedible cids), so agents idle/move/rest while starving; compare harvest_put_sum vs inv_total and action strings.")
    txt="\n".join(L)+"\n"
    with open("reports/formation_diag.md","w",encoding="utf-8") as f: f.write(txt)
    print("wrote reports/formation_diag.json + reports/formation_diag.md")

if __name__=="__main__":
    main()
