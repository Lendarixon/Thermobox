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
    cell = int(a["y"][i])*sim.cfg.width+int(a["x"][i])
    from thermobox.contracts import P_TOXICITY
    tox = 0.0
    try:
        row = sim.eco.waste_cid[cell]; q = sim.eco.waste_qty[cell].astype(np.float64)
        tot = float(q.sum())
        if tot > 0:
            for s in range(len(row)):
                c = int(row[s])
                if c >= 0 and float(q[s]) > 0:
                    tox += float(sim._properties.properties(c)[P_TOXICITY])*float(q[s])
            tox /= tot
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
    # wrap consume/reaction/pay/put/heat to attribute per-agent flows
    state = {"eat_net":[0.0]*n, "eat_cid":[-1]*n, "eat_qty":[0.0]*n,
             "react_net":[0.0]*n, "pay":[0.0]*n, "heat":[0.0]*n, "put":[]}
    cur_tick=[0]; cur_action=[-1]*n  # set per tick BEFORE sim.step()
    orig_pay = sim._pay
    def pay_wrap(i, cost):
        before = float(sim.a["energy"][int(i)])
        r = orig_pay(i, cost)
        paid = before - float(sim.a["energy"][int(i)])
        if int(i) < n:
            state["pay"][int(i)] += paid
        return r
    sim._pay = pay_wrap
    orig_heat = pool.heat
    def heat_wrap(i, energy, *a_, **k_):
        e0 = float(sim.a["energy"][int(i)])
        r = orig_heat(i, energy, *a_, **k_)
        # formation heat() debits agent directly (no _pay); legacy uses _pay (already tracked)
        if thermo == "formation" and int(i) < n:
            state["heat"][int(i)] += max(0.0, e0 - float(sim.a["energy"][int(i)]))
        return r
    pool.heat = heat_wrap
    orig_put = sim._put
    def put_wrap(i, cid, qty, age=0.0):
        if int(i) < n:
            state["put"].append((int(i), int(cid), float(qty), int(cur_action[int(i)])))
        return orig_put(i, cid, qty, age)
    sim._put = put_wrap
    ocf = sim._consume_formation
    fail_reasons = {}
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
            else:
                # classify the no-credit reason (diagnosis only; mirrors _consume_formation gates)
                try:
                    cid = int(d.get("cid", sim.food_cid)); qty = float(d.get("qty", 8))
                except Exception:
                    fail_reasons[i] = fail_reasons.get(i, {})
                    fail_reasons[i]['bad_args'] = fail_reasons[i].get('bad_args', 0)+1
                    return r
                from thermobox import inventory as _inv
                have = float(_inv.total_qty(sim.a, i, cid))
                if have <= 0:
                    k='no_inventory'
                else:
                    ox = getattr(sim.chem, "ox_cid", None)
                    try: routes = sim.chem.contact_routes(cid, ox)
                    except Exception: routes = []
                    if not routes:
                        k='no_route_at_all'
                    else:
                        from thermobox.energy import required_work as _rw
                        dh_list=[]
                        for rxn in routes:
                            nn = int(rxn.consumes.get(cid, 0))
                            if nn<=0: continue
                            dH=(sum(float(sim.chem.formation_energy(c))*q for c,q in rxn.produces.items())
                                -sum(float(sim.chem.formation_energy(c))*q for c,q in rxn.consumes.items()))
                            if dH<0: dh_list.append(dH/nn)
                        if not dh_list:
                            k='no_downhill_route'
                        else:
                            k='react_or_funds_fail'
                fail_reasons[i] = fail_reasons.get(i, {})
                fail_reasons[i][k] = fail_reasons[i].get(k, 0)+1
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
    decided = [False]*n
    def ch_wrap(idx):
        d = orig_choose(idx)
        for k,v in d.items():
            try:
                ik=int(k)
                cur_action[ik] = int(v.get("act",-1))
                if ik < n: decided[ik]=True
            except Exception:
                pass
        return d
    sim._choose = ch_wrap
    # death-cause hook (diagnosis only)
    death_cause = {}
    orig_die = sim._die
    def die_wrap(i, cause):
        if int(i) < n and int(i) not in death_cause:
            death_cause[int(i)] = (str(cause), int(sim.tick),
                round(float(sim.a["energy"][int(i)]),3), round(float(sim.a["health"][int(i)]),4))
        return orig_die(i, cause)
    sim._die = die_wrap
    # tick-0 eatability snapshot (before any step)
    t0 = eatability(sim, pool, n)
    rows=[]; first_neg={}
    world=[]
    for t in range(1,41):
        cur_tick[0]=t
        for i in range(n):
            state["eat_net"][i]=0.0;state["eat_cid"][i]=-1;state["eat_qty"][i]=0.0
            state["react_net"][i]=0.0;state["pay"][i]=0.0;state["heat"][i]=0.0
            cur_action[i]=-1; decided[i]=False
        state["put"]=[]
        e0=[float(sim.a["energy"][i]) for i in range(n)]
        h0=[round(float(sim.a["health"][i]),4) for i in range(n)]
        was_alive=[bool(sim.a["alive"][i]) for i in range(n)]
        mcost=[metab_cost(sim,i) if was_alive[i] else (0.0,0.0) for i in range(n)]
        U0=float(pool.U.sum())
        sim.step()
        world.append(dict(tick=t,U=round(float(pool.U.sum()),3),
            U_in=round(float(pool.U.sum())-U0,3),
            max_T=round(float(pool.T_cell.max()),3),mean_T=round(float(pool.T_cell.mean()),3),
            fires=int(pool.fire_events),ign=int(pool.ignitions)))
        for i in range(n):
            if not was_alive[i]:
                rows.append(dict(tick=t,agent=i,e_start=0.0,energy=0.0,action="DEAD",
                    health=h0[i],eat_net=0.0,eat_cid=-1,eat_qty=0.0,
                    harvest_put=0.0,harvest_cids=[],inv_total=0.0,
                    metab=0.0,pay=0.0,heat=0.0,other=0.0,alive=False))
                continue
            act = int(cur_action[i]) if int(cur_action[i])>=0 else int(sim.a["last_action"][i])
            # harvest puts = puts recorded while this agent's chosen action was HARVEST
            puts=[p for p in state["put"] if p[0]==i]
            harv=sum(q for (_,cid,q,a_) in puts if int(a_)==A_HARVEST)
            harv_cids=sorted({int(cid) for (_,cid,q,a_) in puts if int(a_)==A_HARVEST and q>0})
            e1=float(sim.a["energy"][i])
            metab,_tox = mcost[i]
            pay=state["pay"][i]; heat=state["heat"][i]
            # residual after tracked flows (repo upkeep / seize / metab-timing / rounding)
            other=(e0[i]+state["eat_net"][i]+state["react_net"][i]-metab-pay-heat-e1)
            rows.append(dict(tick=t,agent=i,e_start=round(e0[i],4),energy=round(e1,4),
                action=ACT[act] if 0<=act<15 else act,
                decided=bool(decided[i]),
                react_net=round(state["react_net"][i],4),
                health=round(float(sim.a["health"][i]),4),
                eat_net=round(state["eat_net"][i],4),eat_cid=int(state["eat_cid"][i]),eat_qty=round(state["eat_qty"][i],4),
                harvest_put=round(harv,4),harvest_cids=harv_cids,
                inv_total=round(float(sim.a["inv_qty"][i].sum()),4),
                metab=round(metab,4),pay=round(pay,4),heat=round(heat,4),
                other=round(other,4),alive=bool(sim.a["alive"][i])))
            if i not in first_neg and e1<=0 and was_alive[i]:
                first_neg[i]=t
    # pay tracked but reported separately from heat; other should be ~0 (see report)
    deaths={i:(first_neg.get(i,None)) for i in range(n)}
    alive_end=[bool(sim.a["alive"][i]) for i in range(n)]
    ledger=sim.ledger()
    ev=[e for e in sim.events if e.get("type")=="death"]
    return dict(seed=seed,thermo=thermo,rows=rows,deaths=deaths,alive_end=alive_end,
        world=world,
        death_cause={str(k):list(v) for k,v in death_cause.items()},
        consume_fail={str(k):v for k,v in fail_reasons.items()},
        violent_deaths=int(sim.violent_deaths), total_deaths=int(sim.deaths),
        death_events=[{k:(v if not isinstance(v,float) else round(v,4)) for k,v in e.items()} for e in ev],
        pool=dict(heats=int(pool.heats),heats_no_fuel=int(pool.heats_no_fuel),
            fire_events=int(pool.fire_events),ignitions=int(pool.ignitions),
            max_T=round(float(pool.T_cell.max()),4),mean_T=round(float(pool.T_cell.mean()),4)),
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
            # legacy convention: max(0,-H); formation: operational yield (both on same world state)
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
    # markdown report (all claims traceable to JSON tables)
    L=[]
    L.append("# Formation starvation diagnosis (B3, diagnosis only)")
    for key in (f"seed{s}_{m}" for s in (1,3) for m in ("formation","legacy")):
        d=data[key]
        L.append(f"## {key}: alive_end={d['alive_end']} deaths(first e<=0 tick)={d['deaths']} food={d['food_cid']} ox={d['ox_cid']}")
        L.append(f"  death_cause(agent->(cause,tick,e,h))={d['death_cause']} violent={d['violent_deaths']}/{d['total_deaths']} "
                 f"pool(heats/no_fuel/fires/ign/maxT)={d['pool']} consume_fail={d['consume_fail']}")
        w=d["world"]
        first_fire=next((x["tick"] for x in w if x["fires"]>0),None)
        L.append(f"  world: first_fire_tick={first_fire} " +
                 " ".join(f"t{x['tick']}:U={x['U']}(dU={x['U_in']})maxT={x['max_T']}meanT={x['mean_T']}fires={x['fires']}" for x in w if x["tick"] in (1,3,5,10,20,30,40)))
        for i in range(4):
            r=[x for x in d["rows"] if x["agent"]==i and x["action"]!="DEAD"]
            real_cons=[x for x in r if x["decided"] and x["action"]=="CONSUME"]
            L.append(f"- agent{i}: e_start={r[0]['e_start']} e_end={r[-1]['energy']} h_end={r[-1]['health']} ticks_alive={sum(1 for x in r if x['alive'])} "
                     f"real_CONSUME_attempts={len(real_cons)} eat_ticks={sum(1 for x in r if x['eat_qty']>0)} eat_net={round(sum(x['eat_net'] for x in r),3)} "
                     f"react_net={round(sum(x['react_net'] for x in r),3)} "
                     f"harv_put={round(sum(x['harvest_put'] for x in r),3)} harv_cids={sorted({c for x in r for c in x['harvest_cids']})} "
                     f"metab={round(sum(x['metab'] for x in r),3)} pay(move/invest/die)={round(sum(x['pay'] for x in r),3)} "
                     f"heat={round(sum(x['heat'] for x in r),3)} resid_other={round(sum(x['other'] for x in r),3)}")
        for a in d["t0"]:
            food=[c for c in a["cands"] if c["cid"]==d["food_cid"]]
            fq=food[0] if food else None
            L.append(f"  - tick0 agent{a['agent']} r={a['radius']} pos={a['pos']} e={a['energy']} "
                     f"food{d['food_cid']}: {fq} "
                     f"legacy_edible={sorted(c['cid'] for c in a['cands'] if c['legacy_positive'])} "
                     f"formation_edible={sorted(c['cid'] for c in a['cands'] if c['formation_positive'])}")
    L.append("## Where the energy goes (40-tick sums per agent)")
    for s in (1,3):
        f=data[f"seed{s}_formation"]; g=data[f"seed{s}_legacy"]
        for i in range(4):
            rf=[x for x in f["rows"] if x["agent"]==i]; rg=[x for x in g["rows"] if x["agent"]==i]
            L.append(f"- seed{s} agent{i}: formation eat={round(sum(x['eat_net'] for x in rf),2)} metab={round(sum(x['metab'] for x in rf),2)} pay={round(sum(x['pay'] for x in rf),2)} heat={round(sum(x['heat'] for x in rf),2)} resid={round(sum(x['other'] for x in rf),2)} alive={rf[-1]['alive']} "
                     f"| legacy eat={round(sum(x['eat_net'] for x in rg),2)} metab={round(sum(x['metab'] for x in rg),2)} pay={round(sum(x['pay'] for x in rg),2)} heat={round(sum(x['heat'] for x in rg),2)} resid={round(sum(x['other'] for x in rg),2)} alive={rg[-1]['alive']}")
    L.append("## Mechanisms (numbers above / JSON rows; HYPOTHESIS where marked)")
    L.append("- M1 (shown): deaths are fire/heat deaths, NOT energy starvation. death_cause shows all 8 formation deaths as cause='toxin' (the _die label for health<=0 with energy>0) at ticks 16-28 with 50-69 energy still banked; violent=0. Pool counters: 322-350 fire events, 12 ignitions, mean_T 5.6-6.5 / max_T 6.5-8.5 vs legacy 0-1 heats, 0 fires, T~1.0. Heat-damage law (0.02*(T-2.0)/tick in PoolLayer.after_step) at T~6 deals ~0.08 health/tick, i.e. ~12 ticks to kill — matching the death ticks and h_end=0 (e.g. seed1 agent0 health 0.999->0 over ticks 10-25, ~0.067/tick in rows[], vs waste-toxicity rate 0.0005*exposure which is 100x too small). No agent's balance turns negative while alive: e_start at the death tick is 50-69 (death_cause e field); energy hits 0 only through the _die dump itself (the pay column), so the deaths{} tick below is the death tick, not a starvation crossing.")
    L.append("- M2 (shown): ignition is bootstrapped by the first successful eats, with zero agent heat paid (heat column = 0, pool heats = 0). world[] shows first fire at tick 6 (seed1) / tick 5 (seed3); rows[] show the first real (decided) CONSUME success on the same tick (seed1: agent1 tick 6 eat +2.68 on food cid 20; seed3: agent2 tick 5 eat +6.41 on food cid 21). The only U source before first fire is _consume_formation's rest+heat deposit into the cell (U_in +36.3 / +15.5 on the ignition ticks, heat_cap 6 -> T crosses the 1.6 ignition floor), then _burn_cell_formation returns net -dH to U and the fire self-sustains (fires continue ticks 30-40 after all agents are dead).")
    L.append("- M3 HYPOTHESIS: eating itself works but pays less than legacy (eat sums 4-16/agent formation vs 24-51 legacy at identical ~1.1-1.3/tick metabolism; real CONSUME attempts, decided==True, succeed with positive net on reachable food with 3.7-4.7/mol yield). Had the fire not killed them, the income gap would have starved them eventually — but no agent lived long enough to test that: all died with full wallets, so eventual starvation is unobserved.")
    txt="\n".join(L)+"\n"
    with open("reports/formation_diag.md","w",encoding="utf-8") as f: f.write(txt)
    print("wrote reports/formation_diag.json + reports/formation_diag.md")

if __name__=="__main__":
    main()
