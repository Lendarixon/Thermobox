"""Exact action/RNG parity; independent snapshot and candidate references."""
import copy
import numpy as np
import pytest
import play
from thermobox import body_batch as batch
from thermobox.decide_energy import choose_body, body_snapshot
from thermobox.contracts import K_PLACE, K_RECIPE


def fork(sim):
    other = copy.copy(sim)
    other.rng = copy.deepcopy(sim.rng)
    other.body_rejections = dict(sim.body_rejections)
    other.body_decision_times = []
    other._decide_snaps = {}
    return other


@pytest.mark.parametrize('seed', [1, 2])
def test_every_alive_agent_every_tick(seed):
    sim = play.build_game(play.build_parser().parse_args(['--seed', str(seed)])).sim
    sim.body_batch = True
    for tick in range(150):
        sim.step()
        idx = np.flatnonzero(sim.a['alive'])
        ref, actual = fork(sim), fork(sim)
        expected = choose_body(ref, idx)
        got = batch.choose_body_batch(actual, idx)
        assert got == expected, (seed, tick, [(i, expected[i], got[i]) for i in idx if expected[i] != got[i]])
        assert actual.rng.bit_generator.state == ref.rng.bit_generator.state
        assert actual.body_encounters == ref.body_encounters
        assert actual.body_rejections == ref.body_rejections


class RecordRNG:
    def __init__(self, rng):
        self.rng, self.calls = copy.deepcopy(rng), []

    def integers(self, *args, **kwargs):
        return self.rng.integers(*args, **kwargs)

    def normal(self, means, sigma):
        self.calls.append((means.copy(), sigma.copy()))
        return self.rng.normal(means, sigma)


def randomized_sim(seed, n=8):
    sim = play.build_game(play.build_parser().parse_args(['--agents', str(n), '--seed', str(seed)])).sim
    rng = np.random.default_rng(seed)
    a = sim.a
    # Include observed recipes, nutrients, expired and invalid evidence, duplicate keys,
    # repeated remembered cells, co-reactants, zero holdings and energy constraints.
    idx = np.flatnonzero(a['alive'])
    sim.tick = 40
    sim._observe_batch(idx)
    for i in idx:
        a['body'][i] *= rng.uniform(.1, 2., a['body'].shape[1])
        a['energy'][i] = rng.uniform(0, 200)
        for key in ('m_conf', 'body_m_conf'):
            a[key][i] = rng.choice([0., .3, 1.], 32)
        for key in ('m_stamp', 'body_m_stamp'):
            a[key][i] = rng.integers(-100, 100, 32)
        a['inv_cid'][i] = rng.choice([-1, 0, 1, sim.food_cid], 8)
        a['inv_qty'][i] = rng.uniform(0, 4, 8)
        a['m_kind'][i, :4] = K_RECIPE
        a['m_val'][i, :4, 0] = rng.choice([-1., .5, float(len(sim.body_recipes)), 0.], 4)
    return sim, idx


@pytest.mark.parametrize('seed', range(6))
def test_snapshot_and_candidate_kernels_against_reference(seed):
    sim, idx = randomized_sim(seed, 300 if seed == 5 else 8)
    rows, data = batch.prepare(sim, idx)
    ri, rf, atoms, co, pi, pf, counts, deficit, prices, env, params = data
    for row, i in enumerate(idx):
        snap = body_snapshot(sim, i)
        nr, np_, limiting = counts[row]
        assert nr == len(snap.routes) and np_ == len(snap.places)
        assert limiting == snap.limiting
        np.testing.assert_array_equal(params[row, :2], [snap.gamma, snap.phi])
        np.testing.assert_array_equal(deficit[row], snap.deficit)
        # Only dot products in procurement/candidate value change summation order.
        np.testing.assert_allclose(prices[row], snap.prices, rtol=1e-12, atol=0)
        np.testing.assert_array_equal(env[row], snap.environment)
        for p, place in enumerate(snap.places):
            np.testing.assert_array_equal(pi[row, p], place[:3])
            np.testing.assert_array_equal(pf[row, p], place[3:])
        for r, route in enumerate(snap.routes):
            assert ri[row, r, 0] == route['cid']
            np.testing.assert_array_equal(rf[row, r, :4], [route[k] for k in ('n', 'net', 'work', 'conf')])
            np.testing.assert_array_equal(atoms[row, r], route['atoms'])
            np.testing.assert_array_equal(co[row, r], route['co'])
        cids, inputs, head = batch.portfolio_arrays(ri[row], rf[row], atoms[row], co[row], nr,
                                                  rows['inv_cid'][row], rows['inv_qty'][row])
        np.testing.assert_array_equal(cids, snap.cids)
        np.testing.assert_array_equal(inputs, snap.consumes)
        cargo = {int(c): float(q) for c, q in zip(rows['inv_cid'][row], rows['inv_qty'][row]) if c >= 0}
        np.testing.assert_array_equal(head, snap.stock_head(cargo))
        for cell in pi[row, :np_, 0]:
            np.testing.assert_array_equal(batch.environment_at(cell, pi[row], pf[row], np_, sim.cfg.n_elements),
                                          snap.environment_at(cell))
        np.testing.assert_array_equal(batch.stock_with(head, env[row], 0 if len(head) else -1, .5),
                                      np.r_[head + (np.eye(1, len(head), 0)[0]*.5 if len(head) else 0), env[row]])
        for cid in (-1, 0, sim.food_cid):
            assert batch.column(cids, cid) == snap.columns.get(cid, -1)
    ref, actual = fork(sim), fork(sim)
    ref.rng, actual.rng = RecordRNG(sim.rng), RecordRNG(sim.rng)
    expected, got = choose_body(ref, idx), batch.choose_body_batch(actual, idx)
    assert got == expected
    for (rm, rs), (bm, bs) in zip(ref.rng.calls, actual.rng.calls):
        np.testing.assert_allclose(bm, rm, rtol=1e-12, atol=0)
        np.testing.assert_array_equal(bs, rs)


def test_dot_randomized():
    rng = np.random.default_rng(80)
    for _ in range(100):
        a, b = rng.uniform(.01, 10, (2, 16))
        assert batch.dot(a, b) == pytest.approx(float(a @ b), rel=1e-12, abs=0)


@pytest.mark.parametrize('seed', [1, 2])
def test_full_trajectory_reference_and_batch(seed):
    args = play.build_parser().parse_args(['--seed', str(seed)])
    ref, actual = play.build_game(args).sim, play.build_game(args).sim
    ref.body_batch, actual.body_batch = False, True
    for tick in range(150):
        ref.step()
        actual.step()
        for field in ref.a:
            np.testing.assert_array_equal(actual.a[field], ref.a[field], err_msg=f'{tick}: {field}')
        for field in ('stock', 'bio', 'waste_cid', 'waste_qty'):
            np.testing.assert_array_equal(getattr(actual.eco, field), getattr(ref.eco, field))
        assert (actual.births, actual.deaths, actual.trades_total) == (ref.births, ref.deaths, ref.trades_total)
        assert actual.rng.bit_generator.state == ref.rng.bit_generator.state


@pytest.mark.parametrize('n', [8, 300])
def test_market_kernel_randomized(n):
    sim, idx = randomized_sim(42, n)
    rows, snapshots = batch.prepare(sim, idx)
    rng = np.random.default_rng(51)
    give, get = rng.choice([0, 1, sim.food_cid], (2, len(idx)*3))
    q, r = rng.uniform(0, 2, (2, len(give)))
    offsets = np.arange(0, len(give)+1, 3, dtype=np.int64)
    kernel = batch.market_kernel if n >= 256 else batch.market_serial
    values = kernel(*snapshots, rows['inv_cid'], rows['inv_qty'], sim.body_mass, sim.body_k_syn,
                    sim.body_energy_cap, offsets, give, q, get, r)
    from thermobox.inventory import contents
    for row, i in enumerate(idx):
        snap, cargo = body_snapshot(sim, i), contents(sim.a, i)
        for j in range(offsets[row], offsets[row+1]):
            expected = snap.exchange(cargo, int(give[j]), q[j], int(get[j]), r[j])
            if np.isfinite(expected):
                np.testing.assert_allclose(values[j], expected, rtol=1e-12, atol=0)
            else:
                assert values[j] == expected


@pytest.mark.parametrize('n', [8, 300])
def test_partner_sensor_randomized(n):
    from thermobox.decide_energy import _sense_trade_partners
    sim, idx = randomized_sim(17, n)
    a, rng = sim.a, np.random.default_rng(72)
    a['x'][idx], a['y'][idx] = rng.integers(0, 4, (2, len(idx)))
    a['inv_qty'][idx, 0] = 0
    alive = np.flatnonzero(a['alive'])
    cells = a['y'][alive].astype(np.int64)*sim.cfg.width+a['x'][alive]
    order = np.argsort(cells, kind='stable')
    offsets = np.r_[0, np.cumsum(np.bincount(cells, minlength=sim.cfg.width*sim.cfg.height))].astype(np.int64)
    has_cargo = np.any(a['inv_cid'][idx] >= 0, axis=1)
    rawids, rawqty = _sense_trade_partners(a, None, members=alive, packed=True)
    savedids, savedqty = rawids.copy(), rawqty.copy()
    kernel = batch.sense_partners_kernel if n >= 256 else batch.sense_partners_serial
    bounds, ids, cids, qty = kernel(idx, cells, has_cargo, alive, a['id'][alive], order, offsets, rawids, rawqty)
    for row, i in enumerate(idx):
        expected = _sense_trade_partners(a, int(i)) if has_cargo[row] else {}
        got = {int(ids[j]): {int(c): float(q) for c, q in zip(cids[j], qty[j]) if c >= 0}
               for j in range(bounds[row], bounds[row+1])}
        assert got == {int(a['id'][j]): d for j, d in expected.items()}
    np.testing.assert_array_equal(rawids, savedids)
    np.testing.assert_array_equal(rawqty, savedqty)


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_observation_kernel_against_reference(seed):
    from thermobox.body_observe import observe_body_batch
    sim, idx = randomized_sim(seed, 300 if seed == 3 else 8)
    actual = fork(sim)
    actual.a = {k: v.copy() for k, v in sim.a.items()}
    sim.body_seen_waste, actual.body_seen_waste = {}, {}
    # Several overwrite/decay cycles and both clipped and in-range rays.
    for _ in range(5):
        sim.tick += 1
        actual.tick = sim.tick
        for i in idx:
            sim._observe_body(int(i))
        observe_body_batch(actual, idx)
        for field in sim.a:
            np.testing.assert_array_equal(actual.a[field], sim.a[field], err_msg=field)
        assert sim.body_seen_waste == actual.body_seen_waste
        assert sim.rng.bit_generator.state == actual.rng.bit_generator.state
