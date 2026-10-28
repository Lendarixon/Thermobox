"""Land productivity experiments for the optional SoilLayer (CPU only).

Modes:
  forced    scripted population applies carried matter to its cell each tick
            (treatment) vs identical run without application (control).
            Measures the yield response through the existing Liebig regrowth.
  emergence normal agents with enable_soil: does application behaviour appear
            and persist? Compared against paired layer-off runs, same seeds.
  all       both, plus viability (alive >= 300) and mass-closure gates.

Mass closure: abs(ledger mass_drift) < 1e-3 on every run.
Default: 3 seeds x 1500 ticks x 1000 agents, 32x32 world, CPU only.
"""
import argparse
import sys
import time

import numpy as np

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox import inventory as inv
from thermobox.world_soil import enable_soil


def make_sim(seed, n_agents, width=32, height=32, soil=False, **soil_kw):
    cfg = WorldConfig(seed=seed, width=width, height=height,
                      n_agents=n_agents, max_agents=2 * n_agents)
    sim = Sim(cfg)
    layer = enable_soil(sim, **soil_kw) if soil else None
    return sim, layer


class HarvestLog:
    """Measurement-only wrapper around Ecology.harvest_bio (scripts only)."""

    def __init__(self, sim):
        self.sim = sim
        self.per_cell = np.zeros(sim.eco.n_cells, dtype=np.float64)
        self.total = 0.0
        eco = sim.eco
        self._orig = eco.harvest_bio

        def wrapped(cell, kind, amount):
            taken = self._orig(cell, kind, amount)
            self.per_cell[int(cell)] += taken
            self.total += taken
            return taken

        eco.harvest_bio = wrapped

    def close(self):
        self.sim.eco.harvest_bio = self._orig


def forced_apply(sim, layer, max_qty=2.0):
    """Scripted behaviour: agents return inedible carried matter to the soil.

    Edible biomass (food cids) is skipped: dumping meals on the ground is
    starvation, not fertilisation. Only waste/limiting-rich compounds go in.
    """
    a = sim.a
    skip = set(int(c) for c in sim.food_cids)
    n = 0
    for i in np.flatnonzero(a['alive']):
        cargo = inv.contents(a, int(i))
        options = {c: q for c, q in cargo.items() if c not in skip}
        if not options:
            continue
        cid = max(options, key=lambda c: options[c])
        if layer.apply(int(i), int(cid), min(max_qty, options[cid])) > 0:
            n += 1
    return n


def run_forced(seed, ticks, n_agents):
    out = {}
    for tag, do_apply in (("control", False), ("treated", True)):
        sim, layer = make_sim(seed, n_agents, soil=True)
        log = HarvestLog(sim)
        applied = 0
        for _ in range(ticks):
            if do_apply:
                applied += forced_apply(sim, layer)
            sim.step()
        drift = abs(sim.ledger()['mass_drift'])
        alive = int(sim.a['alive'].sum())
        out[tag] = dict(harvest=log.total, applied_mass=float(layer.applied.sum()),
                        n_applied=applied, alive=alive, drift=drift)
        log.close()
    t, c = out["treated"], out["control"]
    denom = max(1e-9, c["harvest"])
    out["effect"] = dict(extra_harvest=t["harvest"] - c["harvest"],
                         rel_gain=(t["harvest"] - c["harvest"]) / denom)
    return out


def run_emergence(seed, ticks, n_agents, soil):
    sim, layer = make_sim(seed, n_agents, soil=soil)
    log = HarvestLog(sim)
    for _ in range(ticks):
        sim.step()
    drift = abs(sim.ledger()['mass_drift'])
    alive = int(sim.a['alive'].sum())
    res = dict(harvest=log.total, alive=alive, drift=drift)
    log.close()
    if layer is not None:
        m = layer.metrics()
        per_cell_app = layer.applied.copy()
        per_cell_harv = np.zeros(sim.eco.n_cells)
        for tick, cell, taken in layer.harvest_log:
            per_cell_harv[cell] += taken
        if per_cell_app.std() > 0 and per_cell_harv.std() > 0:
            corr = float(np.corrcoef(per_cell_app, per_cell_harv)[0, 1])
        else:
            corr = 0.0
        res.update(dict(applier_share=m['soil_applier_share'],
                        appliers=m['soil_appliers'],
                        learning_updates=m['soil_learning_updates'],
                        applied_mass=m['soil_applied_mass'],
                        app_harvest_corr=corr))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', default='all', choices=('forced', 'emergence', 'all'))
    ap.add_argument('--ticks', type=int, default=1500)
    ap.add_argument('--agents', type=int, default=1000)
    ap.add_argument('--seeds', default='1,2,3')
    ap.add_argument('--quick', action='store_true',
                    help='smoke: 1 seed x 150 ticks x 100 agents')
    args = ap.parse_args()
    seeds = [int(s) for s in args.seeds.split(',')]
    if args.quick:
        seeds, ticks, nagents = seeds[:1], 150, 100
    else:
        ticks, nagents = args.ticks, args.agents
    t0 = time.time()
    ok = True
    if args.mode in ('forced', 'all'):
        print('== FORCED (scripted application) ==')
        for s in seeds:
            r = run_forced(s, ticks, nagents)
            c, t, e = r['control'], r['treated'], r['effect']
            print('seed %d control_harv=%.1f treated_harv=%.1f extra=%.1f rel=%+.3f '
                  'applied_mass=%.1f alive %d/%d drift %.2e/%.2e'
                  % (s, c['harvest'], t['harvest'], e['extra_harvest'], e['rel_gain'],
                     t['applied_mass'], c['alive'], t['alive'], c['drift'], t['drift']))
            ok &= c['drift'] < 1e-3 and t['drift'] < 1e-3
            ok &= c['alive'] >= 300 and t['alive'] >= 300
    if args.mode in ('emergence', 'all'):
        print('== EMERGENCE (normal agents, soil on vs off) ==')
        for s in seeds:
            on = run_emergence(s, ticks, nagents, soil=True)
            off = run_emergence(s, ticks, nagents, soil=False)
            print('seed %d ON : harvest=%.1f alive=%d share=%.3f appliers=%d '
                  'updates=%d app_mass=%.1f corr(app,harv)=%+.3f drift=%.2e'
                  % (s, on['harvest'], on['alive'], on['applier_share'], on['appliers'],
                     on['learning_updates'], on['applied_mass'],
                     on['app_harvest_corr'], on['drift']))
            print('seed %d OFF: harvest=%.1f alive=%d drift=%.2e'
                  % (s, off['harvest'], off['alive'], off['drift']))
            ok &= on['drift'] < 1e-3 and off['drift'] < 1e-3
            ok &= on['alive'] >= 300
    print('elapsed %.0fs gates %s' % (time.time() - t0, 'PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
