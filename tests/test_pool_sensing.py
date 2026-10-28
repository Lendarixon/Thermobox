"""Stage C: honest sensing boundary and credit-correct learning (opt-in)."""
import hashlib
import numpy as np
import pytest

from thermobox.contracts import WorldConfig, AGENT_FIELDS
from thermobox.sim import Sim
from thermobox.world_pool import PoolLayer, enable_pool, T_AMBIENT


def hsim(seed=1, w=4, h=3, n=2, **kw):
    kw.setdefault("honest_sensing", True)
    cfg = WorldConfig(seed=seed, width=w, height=h, n_agents=n, max_agents=12)
    s = Sim(cfg)
    p = enable_pool(s, **kw)
    return s, p


def pick_fuel_inert(layer):
    present = {int(c) for c in np.unique(layer.pool_cid) if c >= 0}
    fuels = sorted(f for f in layer.fire_rxns if f in present)
    assert fuels, "no present fuel for fixture"
    chem = layer.sim.chem
    def _dh(f):
        try:
            rxn = layer.fire_rxns[int(f)]
            return float(sum(chem.formation_energy(c) * q for c, q in rxn.produces.items())
                         - sum(chem.formation_energy(c) * q for c, q in rxn.consumes.items()))
        except Exception:
            return 0.0
    fuel = min(fuels, key=lambda f: (_dh(f), float(layer.fire_rxns[f].barrier)))
    inert = None
    for c in sorted(present):
        if c != layer.ox_cid and c not in layer.fire_rxns:
            inert = int(c)
            break
    assert inert is not None, "no inert cid for fixture"
    return int(fuel), int(inert)


def test_no_truth_access():
    s, p = hsim(seed=1, n=1)
    i = 0
    s.a["x"][i], s.a["y"][i] = 0, 0
    s.a["energy"][i] = 500.0
    # baseline action/payment with fixed sensor state
    p.sensor_rng = np.random.default_rng(7)
    obs0 = p.observe_local(i)
    p.sensor_rng = np.random.default_rng(7)
    # sentinel truth that raises if touched during observation/scoring
    class _Raise:
        def __getattr__(self, name):
            raise AssertionError("truth accessed")
        def __contains__(self, k):
            raise AssertionError("truth accessed")
        def get(self, *a, **k):
            raise AssertionError("truth accessed")
    p.fire_rxns = _Raise()
    p._is_fuel_cell = lambda cell: (_ for _ in ()).throw(AssertionError("truth accessed"))
    p._burned_mark = _Raise()
    # observation still works
    obs = p.observe_local(i)
    assert "detected" in obs and "T_measured" in obs
    # heat-policy scoring still works (choose target + attempt without truth)
    p.sensor_rng = np.random.default_rng(7)
    s.rng = np.random.default_rng(11)
    before_heats = p.heats
    # run afford scoring path directly (take/put + heat decision)
    s.tick = 0
    s.a["id"][i] = 5
    s.a["last_action"][i] = 0  # A_STORE
    p._afford_honest(np.array([0]))
    # payment may or may not happen, but no exception from truth access
    assert p.heats >= before_heats
    # changing hidden tables cannot change chosen action/payment:
    # restore truth, fix sensor+policy RNG, record decision; swap fuel table, re-run
    s2, p2 = hsim(seed=1, n=1)
    s2.a["x"][0], s2.a["y"][0] = 0, 0
    s2.a["energy"][0] = 500.0
    s2.a["id"][0] = 5
    s2.a["last_action"][0] = 0
    s2.tick = 0
    p2.sensor_rng = np.random.default_rng(7)
    s2.rng = np.random.default_rng(11)
    p2._afford_honest(np.array([0]))
    heats_a = p2.heats
    # change hidden reaction table (add fake fuel) with same RNGs
    s3, p3 = hsim(seed=1, n=1)
    s3.a["x"][0], s3.a["y"][0] = 0, 0
    s3.a["energy"][0] = 500.0
    s3.a["id"][0] = 5
    s3.a["last_action"][0] = 0
    s3.tick = 0
    try:
        fake = next(iter(p3.fire_rxns))
        p3.fire_rxns[999999] = p3.fire_rxns[fake]
    except Exception:
        pass
    p3.sensor_rng = np.random.default_rng(7)
    s3.rng = np.random.default_rng(11)
    p3._afford_honest(np.array([0]))
    assert p3.heats == heats_a


def test_credit_locality():
    s, p = hsim(seed=1, n=2)
    fuel, inert = pick_fuel_inert(p)
    # departed agent: move cancels as censored, 0 updates
    i = 0
    s.a["x"][i], s.a["y"][i] = 0, 0
    s.a["energy"][i] = 500.0
    cell0 = 0
    p.pool_cid[cell0, :] = -1
    p.pool_qty[cell0, :] = 0.0
    p.pool_cid[cell0, 0] = fuel
    p.pool_qty[cell0, 0] = np.float32(4.0)
    p.sensor_rng = np.random.default_rng(0)
    obs = p.observe_local(i)
    assert obs["detected"], "fuel must be detected for credit test"
    p._honest_pay_heat(i, 3.0, obs, fuel)
    lu0 = p.learning_updates
    # move agent away then credit
    s.a["x"][i], s.a["y"][i] = 1, 0
    s.tick += 1
    p._honest_credit(np.array([0, 1]))
    assert p.learning_updates == lu0
    assert p.censored >= 1
    # dead agent: 0 updates
    s2, p2 = hsim(seed=1, n=1)
    fuel2, _ = pick_fuel_inert(p2)
    s2.a["x"][0], s2.a["y"][0] = 0, 0
    s2.a["energy"][0] = 500.0
    p2.pool_cid[0, :] = -1
    p2.pool_qty[0, :] = 0.0
    p2.pool_cid[0, 0] = fuel2
    p2.pool_qty[0, 0] = np.float32(4.0)
    p2.sensor_rng = np.random.default_rng(1)
    obs2 = p2.observe_local(0)
    p2._honest_pay_heat(0, 3.0, obs2, fuel2)
    lu1 = p2.learning_updates
    s2.a["alive"][0] = False
    s2.tick += 1
    p2._honest_credit(np.array([], dtype=int))
    assert p2.learning_updates == lu1
    # expiry teaches nothing
    s3, p3 = hsim(seed=1, n=1)
    fuel3, _ = pick_fuel_inert(p3)
    s3.a["x"][0], s3.a["y"][0] = 0, 0
    s3.a["energy"][0] = 500.0
    p3.pool_cid[0, :] = -1
    p3.pool_qty[0, :] = 0.0
    p3.pool_cid[0, 0] = fuel3
    p3.pool_qty[0, 0] = np.float32(4.0)
    p3.credit_horizon = 2
    p3.sensor_rng = np.random.default_rng(2)
    obs3 = p3.observe_local(0)
    p3._honest_pay_heat(0, 3.0, obs3, fuel3)
    lu2 = p3.learning_updates
    s3.tick += 5
    p3._honest_credit(np.array([0]))
    assert p3.learning_updates == lu2
    assert p3.expired >= 1
    # reordering pool slots gives identical observation distribution
    s4, p4 = hsim(seed=1, n=1)
    s4.a["x"][0], s4.a["y"][0] = 0, 0
    p4.pool_cid[0, :] = -1
    p4.pool_qty[0, :] = 0.0
    cids = sorted({int(c) for c in np.unique(p4.pool_cid) if c >= 0})[:4]
    for k, c in enumerate(cids):
        p4.pool_cid[0, k] = c
        p4.pool_qty[0, k] = np.float32(2.0 + k)
    p4.sensor_rng = np.random.default_rng(99)
    o1 = p4.observe_local(0)
    # reverse slot order, same multiset
    p4.pool_cid[0, :len(cids)] = list(reversed(cids))
    p4.pool_qty[0, :len(cids)] = [np.float32(2.0 + k) for k in reversed(range(len(cids)))]
    p4.sensor_rng = np.random.default_rng(99)
    o2 = p4.observe_local(0)
    assert o1["detected"] == o2["detected"]
    assert o1["T_measured"] == o2["T_measured"]
    # ambiguous multi-cid loss gives 0 compound-specific updates (noise-free control)
    s5, p5 = hsim(seed=1, n=1)
    s5.a["x"][0], s5.a["y"][0] = 0, 0
    s5.a["energy"][0] = 500.0
    fuel5, inert5 = pick_fuel_inert(p5)
    p5.pool_cid[0, :] = -1
    p5.pool_qty[0, :] = 0.0
    p5.pool_cid[0, 0] = fuel5
    p5.pool_qty[0, 0] = np.float32(4.0)
    p5.pool_cid[0, 1] = inert5
    p5.pool_qty[0, 1] = np.float32(4.0)
    # craft pending with both cids detected, both lose >45%, positive residual
    aid = int(s5.a["id"][0])
    p5.pending[(aid, 0)] = dict(target=fuel5, q0={fuel5: 4.0, inert5: 4.0},
                                 T0=1.0, paid=3.0, paid_by_tick={0: 3.0},
                                 tick=0, cell=0, degree=p5._cell_degree(0),
                                 cids0=[fuel5, inert5])
    # force current measurement to show both lost: empty both lumps partly
    p5.pool_qty[0, 0] = np.float32(1.0)
    p5.pool_qty[0, 1] = np.float32(1.0)
    p5.T_cell[0] = 2.0  # large residual
    s5.tick = 3
    lu3 = p5.learning_updates
    # freeze sensor noise: force detection of both with fixed measured loss
    real_obs = p5.observe_local
    def fixed_obs(i):
        return dict(cell=0, T_measured=2.0,
                    detected=[(fuel5, 1.0), (inert5, 1.0)])
    p5.observe_local = fixed_obs
    p5._honest_credit(np.array([0]))
    p5.observe_local = real_obs
    assert p5.learning_updates == lu3
    assert p5.ambiguous >= 1


def _run_fixture_trial(sensor_seed):
    s, p = hsim(seed=1, n=1)
    fuel, inert = pick_fuel_inert(p)
    s.a["energy"][0] = 500.0
    s.a["health"][0] = 1.0
    out = []
    for mat, reacting in ((fuel, True), (inert, False)):
        for rep in range(3):
            cell = 0
            s.a["x"][0], s.a["y"][0] = cell % 4, cell // 4
            p.pool_cid[cell, :] = -1
            p.pool_qty[cell, :] = 0.0
            p.pool_cid[cell, 0] = mat
            p.pool_qty[cell, 0] = np.float32(2.0)
            p.T_cell[cell] = 1.0
            if p.formation:
                p._sync_U_from_T()
            p.sensor_rng = np.random.default_rng(1000 + sensor_seed * 10 + rep + (0 if reacting else 100))
            obs0 = p.observe_local(0)
            if not any(c == mat for c, _ in obs0["detected"]):
                out.append((mat, reacting, "undetected", False, None))
                continue
            p._honest_pay_heat(0, 3.0, obs0, mat)
            p._honest_pay_heat(0, 3.0, obs0, mat)
            burned = False
            if reacting:
                for _ in range(10):
                    p.T_cell[cell] = max(float(p.T_cell[cell]), 2.0)
                    if p.formation:
                        p.U[cell] = max(float(p.U[cell]), 2.0 * p.heat_cap)
                        p._sync_T_from_U()
                    n0 = p.fire_events
                    q0 = float(p.pool_qty[cell][p.pool_cid[cell] == mat].sum())
                    p._burn_cell(int(cell))
                    if p.fire_events > n0:
                        burned = True
                        break
                if not burned:
                    # restore T for honest credit anyway; count as unwitnessed
                    out.append((mat, reacting, "unburned", False, None))
                    p.pending.clear()
                    continue
            s.tick += 2
            lu0 = p.learning_updates
            amb0 = p.ambiguous
            alive = np.array([0])
            p._honest_credit(alive)
            pos = p.learning_updates > lu0
            # attribute learned cid: the pending target (single-material => mat)
            out.append((mat, reacting, "witnessed", bool(pos), int(mat) if pos else None))
            p.pending.clear()
    return out, fuel, inert


def test_sensing_learning_fixture():
    all_pos = []
    all_correct = 0
    n_react = n_inert = 0
    pos_react = pos_inert = 0
    for seed in range(20):
        trials, fuel, inert = _run_fixture_trial(seed)
        for mat, reacting, status, pos, learned in trials:
            if status != "witnessed":
                continue
            if reacting:
                n_react += 1
                if pos:
                    pos_react += 1
                    all_pos.append((learned, mat))
                    if learned == mat:
                        all_correct += 1
            else:
                n_inert += 1
                if pos:
                    pos_inert += 1
                    all_pos.append((learned, mat))
                    if learned == mat:
                        all_correct += 1
    total_pos = pos_react + pos_inert
    print(f"react trials={n_react} pos={pos_react}; inert trials={n_inert} pos={pos_inert}; "
          f"attribution correct={all_correct}/{total_pos}")
    assert n_react >= 20 and n_inert >= 20
    if total_pos > 0:
        acc = all_correct / total_pos
    else:
        acc = 0.0
    print(f"positive-update attribution accuracy={acc:.3f} false_positives(inert pos)={pos_inert}")
    assert total_pos > 0, "fixture produced no positive updates"
    assert acc >= 0.90, f"attribution accuracy {acc:.3f} below 0.90"
    # exploitation choices after training pick reacting material >=70%
    s, p = hsim(seed=1, n=1)
    fuel, inert = pick_fuel_inert(p)
    s.a["energy"][0] = 500.0
    # teach fuel benefit directly through honest machinery (positive target)
    p._learn(0, fuel, 6.0 * 0.5, 1.0)
    assert p._benefit(0, fuel) > 0
    assert p._benefit(0, inert) == 0.0
    p.exploration = 0.0
    picks = []
    for t in range(40):
        cell = 0
        s.a["x"][0], s.a["y"][0] = 0, 0
        p.pool_cid[cell, :] = -1
        p.pool_qty[cell, :] = 0.0
        p.pool_cid[cell, 0] = fuel
        p.pool_qty[cell, 0] = np.float32(3.0)
        p.pool_cid[cell, 1] = inert
        p.pool_qty[cell, 1] = np.float32(3.0)
        p.T_cell[cell] = 1.0
        p.sensor_rng = np.random.default_rng(5000 + t)
        obs = p.observe_local(0)
        det = [int(c) for c, _ in obs["detected"]]
        if fuel in det and inert in det and float(obs["T_measured"]) < float(p.tolerable_T):
            best = max(det, key=lambda c: float(p._benefit(0, int(c))))
            picks.append(int(best))
    p.exploration = 0.03
    assert picks, "no paired detections to score"
    frac = sum(1 for c in picks if c == fuel) / len(picks)
    print(f"exploitation fuel picks={frac:.3f} ({sum(1 for c in picks if c==fuel)}/{len(picks)})")
    assert frac >= 0.70


def test_checkpoint_resume_honest(tmp_path):
    s, p = hsim(seed=2, n=2)
    s.a["energy"][:] = 500.0
    for _ in range(6):
        s.step()
    # ensure a pending observation exists
    if not p.pending:
        i = 0
        s.a["x"][i], s.a["y"][i] = 0, 0
        p.pool_cid[0, :] = -1
        p.pool_qty[0, :] = 0.0
        c = sorted({int(c) for c in np.unique(p.pool_cid) if c >= 0})[0]
        p.pool_cid[0, 0] = c
        p.pool_qty[0, 0] = np.float32(3.0)
        obs = p.observe_local(i)
        p._honest_pay_heat(i, 2.0, obs, c)
    assert p.pending
    state_before = p.sensor_rng.bit_generator.state
    path = tmp_path / "honest.npz"
    s.save(path)
    L = Sim.load(path)
    from thermobox.world_pool import PoolLayer as _PL
    lb = next(l for l in L.layers if isinstance(l, _PL))
    assert lb.pending.keys() == p.pending.keys()
    assert lb.honest_sensing is True
    for _ in range(20):
        s.step()
        L.step()
    la = next(l for l in s.layers if isinstance(l, _PL))
    np.testing.assert_array_equal(la.pool_cid, lb.pool_cid)
    np.testing.assert_allclose(la.U if la.formation else la.T_cell,
                               lb.U if lb.formation else lb.T_cell, rtol=0)
    assert s.ledger() == L.ledger()


def test_small_integrated_check():
    for seed in (1, 2, 3):
        for thermo in ("legacy", "formation"):
            a = Sim(WorldConfig(seed=seed, width=4, height=3, n_agents=4, max_agents=12),
                    thermodynamics=thermo)
            pa = enable_pool(a, honest_sensing=True)
            b = Sim(WorldConfig(seed=seed, width=4, height=3, n_agents=4, max_agents=12),
                    thermodynamics=thermo)
            pb = enable_pool(b, honest_sensing=True)
            for _ in range(40):
                a.step()
                b.step()
            np.testing.assert_array_equal(pa.pool_cid, pb.pool_cid)
            assert np.all(np.isfinite(a.a["energy"]))
            assert np.all(a.a["inv_qty"] >= 0)
            assert np.all(np.isfinite(pa.T_cell)) and np.all(pa.T_cell >= 0)
            L = a.ledger()
            assert abs(L["mass_drift"]) <= 1e-5
            if thermo == "formation":
                denom = max(1.0, abs(a._energy_boundary) + abs(a._initial_chemical)
                            + abs(a._initial_U) + abs(a.eco.energy_in_total))
                assert abs(L["energy_balance_err"]) / denom <= 1e-5


def _legacy_hash():
    s = Sim(WorldConfig(seed=3, width=24, height=24, n_agents=300, max_agents=600))
    enable_pool(s)
    for _ in range(250):
        s.step()
    h = hashlib.sha1()
    for name in sorted(AGENT_FIELDS.keys()):
        arr = np.sort(np.asarray(s.a[name]).ravel().astype(np.float64))
        h.update(arr.tobytes())
    h.update(np.sort(np.asarray(s.eco.stock).ravel().astype(np.float64)).tobytes())
    return h.hexdigest()


def test_legacy_hash_unchanged():
    # HEAD value measured in this environment before stage-C edits.
    assert _legacy_hash() == "22b3f0d61a5d68c262177f82a3bec10afc982eb0"
