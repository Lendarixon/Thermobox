"""Cell transaction reference checks and process-isolated thread determinism."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
import play
from thermobox import cell_parallel as cp, inventory as inv
from thermobox.body_batch import prepare_market
from thermobox.contracts import A_OFFER, A_CONSUME, WorldConfig
from thermobox.sim import Sim

ROOT = Path(__file__).resolve().parents[1]


def game(seed=1, n=16):
    s = play.build_game(play.build_parser().parse_args(['--seed', str(seed), '--agents', str(n)])).sim
    s.cell_parallel = True
    return s


def clone(s):
    return copy.deepcopy(s, {id(m): m for m in sys.modules.values() if m is not None})


def assert_arrays(a, b):
    for key in a.a:
        np.testing.assert_array_equal(a.a[key], b.a[key], err_msg=key)
    for key, value in vars(a.eco).items():
        if isinstance(value, np.ndarray):
            np.testing.assert_array_equal(value, getattr(b.eco, key), err_msg='eco.'+key)
    assert a.eco.overflow == b.eco.overflow


def test_streams_are_keyed_and_do_not_use_global_rng():
    values = [cp.cell_rng(1, 2, p, c).integers(0, 2**63, size=20)
              for p in (cp.MARKET, cp.INTAKE) for c in (0, 1)]
    assert all(not np.array_equal(a, b) for i, a in enumerate(values) for b in values[i+1:])
    np.testing.assert_array_equal(values[0], cp.cell_rng(1, 2, cp.MARKET, 0).integers(0, 2**63, size=20))


def test_dot_uses_reference_numpy_arithmetic():
    from numba import njit
    @njit
    def dot(a, b):
        return cp._numpy_dot(a, b)
    rng = np.random.default_rng(19)
    for _ in range(1000):
        a, b = rng.uniform(-10, 10, (2, 16))
        assert dot(a, b) == float(a @ b)


def test_inventory_and_rollback_randomized():
    rng = np.random.default_rng(193)
    for trial in range(400):
        a = dict(inv_cid=rng.choice([-1, 0, 1, 2], (2, 8)).astype(np.int32),
                 inv_qty=rng.uniform(.01, 4, (2, 8)).astype(np.float32),
                 inv_age=rng.uniform(0, 10, (2, 8)).astype(np.float32))
        b = {k: v.copy() for k, v in a.items()}
        g, h = 0, 1
        q, r = map(float, rng.uniform(.01, 8, 2))
        for i in range(2):
            assert cp._total(a['inv_cid'][i], a['inv_qty'][i], g) == inv.total_qty(a, i, g)
        pre = {}
        for c, v in list(inv.contents(a, 0).items())+list(inv.contents(a, 1).items()):
            pre[c] = pre.get(c, 0.)+v
        saved = {k: v.copy() for k, v in a.items()}
        sg, sh = np.flatnonzero(a['inv_cid'][0] == g), np.flatnonzero(a['inv_cid'][1] == h)
        ag = float(a['inv_age'][0, sg[0]]) if sg.size else 0.
        ah = float(a['inv_age'][1, sh[0]]) if sh.size else 0.
        gp, gj = 0., 0.
        while gp < q:
            rm = inv.remove(a, 0, g, q-gp)
            if rm <= 0:
                break
            gp += rm
        while gj < r:
            rm = inv.remove(a, 1, h, r-gj)
            if rm <= 0:
                break
            gj += rm
        ok = gp >= q and gj >= r
        if ok:
            ok = inv.add(a, 0, h, gj, ah) == gj
        if ok:
            ok = inv.add(a, 1, g, gp, ag) == gp
        if ok:
            post = {}
            for c, v in list(inv.contents(a, 0).items())+list(inv.contents(a, 1).items()):
                post[c] = post.get(c, 0.)+v
            ok = set(pre) == set(post) and all(np.isclose(pre[c], post[c], rtol=2e-7, atol=1e-9) for c in pre)
        if not ok:
            a = saved
        actual = cp._settle(b['inv_cid'], b['inv_qty'], b['inv_age'], 0, 1, g, q, h, r)
        assert actual == (ok, gp, gj), trial
        for field in a:
            np.testing.assert_array_equal(a[field], b[field], err_msg=f'{trial} {field}')


class FixedPermutation:
    def __init__(self, seed, tick, cell):
        self.rng = cp.cell_rng(seed, tick, cp.MARKET, cell)

    def permutation(self, n):
        return self.rng.permutation(n)


@pytest.mark.parametrize('seed', range(5))
def test_market_against_python_same_proposers(seed):
    s = game(seed+1, 32)
    rng = np.random.default_rng(seed+82)
    alive = np.flatnonzero(s.a['alive'])
    cell = s._cell(0)
    s.a['x'][alive], s.a['y'][alive] = s.a['x'][0], s.a['y'][0]
    s.a['body'][alive] *= rng.uniform(.2, 1.8, (len(alive), 16))
    s.a['inv_cid'][alive, :3] = [0, 1, s.food_cid]
    s.a['inv_qty'][alive, :3] = rng.uniform(.1, 10, (len(alive), 3))
    s.a['inv_age'][alive, :3] = rng.uniform(0, 20, (len(alive), 3))
    s._offers = {}
    for i in alive:
        g, h = rng.choice([0, 1, s.food_cid], 2, replace=False)
        s._offers[int(i)] = dict(act=A_OFFER, give_cid=int(g), want_cid=int(h),
                                give_qty=float(rng.uniform(.01, 3)), want_qty=float(rng.uniform(.01, 3)),
                                target_id=int(rng.choice(s.a['id'][alive])))
    ref = clone(s)
    ref.rng = FixedPermutation(s.cfg.seed, s.tick, cell)
    prepare_market(ref, alive.tolist())
    expected = ref._clear_market_energy(alive.tolist())
    cp.clear_market(s, {cell: alive.tolist()})
    for field in ('inv_cid', 'inv_qty', 'inv_age'):
        np.testing.assert_array_equal(s.a[field], ref.a[field], err_msg=field)
    assert list(s.trades_window) == expected
    assert s.body_rejections == ref.body_rejections
    assert s.body_trade_log == ref.body_trade_log
    assert s.events == ref.events


def test_positive_market_trade_against_reference():
    s = game(1, 2)
    alive = np.flatnonzero(s.a['alive'])
    # The playable builder includes its player; select two trading agents.
    p, j = map(int, alive[:2])
    cell = s._cell(p)
    s.a['x'][j], s.a['y'][j] = s.a['x'][p], s.a['y'][p]
    g, h = map(int, np.flatnonzero(s.a['body_birth'][p] > 0)[:2])
    for i in (p, j):
        s.a['body'][i] = 2*s.a['body_birth'][i]
        s.a['energy'][i] = s.body_energy_cap
        s.a['inv_cid'][i] = -1
        s.a['inv_qty'][i] = 0.
        s._body_census(i, g)
        s._body_census(i, h)
        s._observe_body(i)
    s.a['body'][p, h] = s.a['body_birth'][p, h]
    s.a['body'][j, g] = s.a['body_birth'][j, g]
    inv.add(s.a, p, g, .1, 3.)
    inv.add(s.a, j, h, .1, 7.)
    s._offers = {p: dict(act=A_OFFER, give_cid=g, want_cid=h, give_qty=.01, want_qty=.01)}
    ref = clone(s)
    ref.rng = FixedPermutation(s.cfg.seed, s.tick, cell)
    prepare_market(ref, [p, j])
    expected = ref._clear_market_energy([p, j])
    assert len(expected) == 1, ref.events[-1:]
    cp.clear_market(s, {cell: [p, j]})
    assert list(s.trades_window) == expected
    for field in ('inv_cid', 'inv_qty', 'inv_age'):
        np.testing.assert_array_equal(s.a[field], ref.a[field])
    assert s.events == ref.events


@pytest.mark.parametrize('seed', range(6))
def test_intake_against_python_one_cell(seed):
    s = game(seed+1, 16)
    rng = np.random.default_rng(seed+44)
    alive = np.flatnonzero(s.a['alive'])
    s.a['x'][alive], s.a['y'][alive] = s.a['x'][0], s.a['y'][0]
    s.a['body'][alive] *= rng.uniform(.1, 2., (len(alive), 16))
    s.a['energy'][alive] = rng.uniform(0, s.body_energy_cap, len(alive))
    s.a['inv_cid'][alive, :3] = [0, s.food_cid, s.food_cid]
    s.a['inv_qty'][alive, :3] = rng.uniform(.001, .4, (len(alive), 3))
    s.a['inv_age'][alive, :3] = rng.uniform(0, 20, (len(alive), 3))
    if seed % 2:
        s.eco.waste_cid[s._cell(0)] = [0, 1, 2, 3]  # overflow, no eviction
        s.eco.waste_qty[s._cell(0)] = 1.
    if seed == 4:
        s.eco.stock[s._cell(0)] = 0.
    actions = {int(i): dict(act=A_CONSUME, cid=int(rng.choice([0, s.food_cid])),
                           qty=float(rng.uniform(.001, .8))) for i in alive}
    if seed == 5:
        for d in actions.values():
            d['route'] = 'nutrient'
    ref = clone(s)
    observations = []
    for i, d in actions.items():
        cid = ref._consume_body(i, d)
        if cid is not None:
            observations.append((i, cid))
    ref._learn_props(observations)
    cp.consume_body(s, actions)
    assert_arrays(s, ref)
    assert s.energy_heat == ref.energy_heat
    assert s.body_rejections == ref.body_rejections
    assert s.events == ref.events
    assert vars(s.exchange_audit) == vars(ref.exchange_audit)


def test_single_cell_parallel_vs_same_code_serial(monkeypatch):
    # The procedural 1-cell stock cannot fund 16 genesis bodies. Give this
    # fixture an explicit finite initial inventory before the normal debit.
    from thermobox.ecology import Ecology
    original_init = Ecology.__init__
    def stocked_init(eco, *args, **kwargs):
        original_init(eco, *args, **kwargs)
        eco.stock[:] = 1e6
        eco.cap[:] = 1e6
    monkeypatch.setattr(Ecology, '__init__', stocked_init)
    s = Sim(WorldConfig(seed=2, width=1, height=1, n_agents=16, max_agents=64,
            decider='energy', chem_elements='real', chem_canonical='fast', n_elements=9,
            body_model='chnops_v1'), thermodynamics='formation')
    s.cell_parallel = True
    ref = clone(s)
    ref.cell_parallel_serial = True
    for _ in range(100):
        s.step()
        ref.step()
        assert np.all(s.a['x'][s.a['alive']] == 0) and np.all(s.a['y'][s.a['alive']] == 0)
    assert_arrays(s, ref)
    assert s.rng.bit_generator.state == ref.rng.bit_generator.state
    assert s.events == ref.events
    assert s.body_trade_log == ref.body_trade_log
    assert s.energy_heat == ref.energy_heat


def test_ledger_existing_body_tolerances():
    s = Sim(WorldConfig(seed=1, width=12, height=12, n_agents=8, max_agents=100,
            decider='energy', chem_elements='real', chem_canonical='fast', n_elements=9,
            geography=True, body_model='chnops_v1'), thermodynamics='formation')
    s.cell_parallel = True
    for _ in range(24):
        s.step()
    ledger = s.ledger()
    assert abs(ledger['mass_drift']) < 1e-6
    assert max(abs(x) for x in ledger['element_relative_error']) < 1e-6
    assert abs(ledger['energy_balance_err']) <= 1e-7*max(1., ledger['energy_in']+ledger['energy_heat'])


def test_thread_count_and_repeat_full_state():
    results = []
    for threads in (1, 4, 16, 4):
        env = dict(os.environ, NUMBA_NUM_THREADS=str(threads), THERMOBOX_CELL_PARALLEL='1')
        proc = subprocess.run([sys.executable, '-B', 'scripts/cell_parallel_check.py', 'fingerprint',
                               '--agents', '2000', '--ticks', '100'], cwd=ROOT, env=env,
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
        results.append(json.loads(proc.stdout.strip().splitlines()[-1]))
    out = ROOT/'reports'/'cell_parallel'
    out.mkdir(parents=True, exist_ok=True)
    (out/'fingerprints.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
    assert all(row['hash'] == results[0]['hash'] for row in results)
    assert [row['threads'] for row in results] == [1, 4, 16, 4]
    assert all(row['initial_agents'] >= 2000 and row['ticks'] == 100 for row in results)
    for row in results:
        ledger = row['ledger']
        assert abs(ledger['mass_drift']) < 1e-6
        assert max(abs(x) for x in ledger['element_relative_error']) < 1e-6
        assert abs(ledger['energy_balance_err']) <= 1e-7*max(1., ledger['energy_in']+ledger['energy_heat'])
