"""Task C3: pool heat/take/put as ordinary energy-decider candidates."""
import numpy as np

from thermobox import genetics
from thermobox.contracts import (
    G_ASSIM, G_CARRY, G_TIMEPREF, K_PROP, P_ENERGY_YIELD, WorldConfig,
)
from thermobox.decide_energy import choose, score_pool_row
from thermobox.knowledge import DEFAULT_DECAY
from thermobox.sim import Sim
from thermobox.world_pool import PoolLayer, enable_pool


def _esim(seed=1, w=6, h=5, n=2):
    cfg = WorldConfig(seed=seed, width=w, height=h, n_agents=n,
                      max_agents=12, decider="energy", pool=True)
    s = Sim(cfg)
    p = next(l for l in s.layers if isinstance(l, PoolLayer))
    assert p is not None
    return s, p


def _lump_cell(p, i, cid, qty):
    s = p.sim
    cell = int(s.a["y"][i]) * int(s.cfg.width) + int(s.a["x"][i])
    p.pool_cid[cell, :] = -1
    p.pool_qty[cell, :] = 0.0
    p.pool_cid[cell, 0] = int(cid)
    p.pool_qty[cell, 0] = np.float32(qty)
    p.T_cell[cell] = 1.0
    return cell


def _fuel_cid(p):
    assert p.fire_rxns, "no fire reactions discovered"
    return int(sorted(p.fire_rxns)[0])


def test_legacy_hash_unchanged():
    from tests.test_pool_sensing import _legacy_hash
    assert _legacy_hash() == "22b3f0d61a5d68c262177f82a3bec10afc982eb0"


def test_afford_never_runs_in_energy_mode():
    s, p = _esim(seed=1, n=4)
    s.a["energy"][:] = 500.0

    def _boom(alive):
        raise AssertionError("private pool rule ran in energy mode")

    p._afford = _boom
    p._afford_honest = _boom
    for _ in range(60):
        s.step()
    # learning/physics bookkeeping still ran around the gate
    assert s.tick == 60
    assert np.all(np.isfinite(s.a["energy"]))


def test_no_truth_access():
    s, p = _esim(seed=1, n=1)
    i = 0
    s.a["x"][i], s.a["y"][i] = 0, 0
    s.a["energy"][i] = 500.0
    fuel = _fuel_cid(p)
    _lump_cell(p, i, fuel, 4.0)
    p.sensor_rng = np.random.default_rng(7)
    s.rng = np.random.default_rng(11)

    class _Raise:
        def __getattr__(self, name):
            raise AssertionError("truth accessed: %s" % name)

        def __getitem__(self, key):
            raise AssertionError("truth accessed")

        def get(self, *a, **k):
            raise AssertionError("truth accessed")

    # Fuel tables / burn marks / chem + eco truth must stay untouched by
    # candidate scoring; sensing (observe_local, believed_properties) is the
    # only allowed contact, as in the honest-sensing tests.
    def _boom(*a, **k):
        raise AssertionError("truth accessed")

    p.fire_rxns = _Raise()
    p._is_fuel_cell = lambda cell: (_ for _ in ()).throw(
        AssertionError("truth accessed"))
    p._burned_mark = _Raise()
    s.chem.properties = _boom
    s.chem.exergy_value = _boom
    out = choose(s, np.array([0]))
    assert 0 in out and "act" in out[0]

    # Decision invariance: changing hidden fuel tables and distant-cell lumps
    # (matter the agent never sensed) must not change the decision.
    s2, p2 = _esim(seed=1, n=1)
    s2.a["x"][0], s2.a["y"][0] = 0, 0
    s2.a["energy"][0] = 500.0
    fuel2 = _fuel_cid(p2)
    _lump_cell(p2, 0, fuel2, 4.0)
    p2.sensor_rng = np.random.default_rng(7)
    s2.rng = np.random.default_rng(11)
    ref = choose(s2, np.array([0]))[0]

    s3, p3 = _esim(seed=1, n=1)
    s3.a["x"][0], s3.a["y"][0] = 0, 0
    s3.a["energy"][0] = 500.0
    fuel3 = _fuel_cid(p3)
    _lump_cell(p3, 0, fuel3, 4.0)
    # distant-cell truth changes + hidden fuel-table change
    far = p3.C - 1
    p3.pool_cid[far, :] = fuel3
    p3.pool_qty[far, :] = np.float32(50.0)
    try:
        fake = next(iter(p3.fire_rxns))
        p3.fire_rxns[999999] = p3.fire_rxns[fake]
    except Exception:
        pass
    p3.sensor_rng = np.random.default_rng(7)
    s3.rng = np.random.default_rng(11)
    got = choose(s3, np.array([0]))[0]
    assert got["act"] == ref["act"], (got, ref)


def _score_row(s, p, i):
    """Deterministic mu values for agent i's current pool candidates."""
    a = s.a
    gamma = float(genetics.trait(a["genome"][i], G_TIMEPREF))
    eff = min(0.95, 0.8 * float(genetics.trait(a["genome"][i], G_ASSIM)))
    carry = float(genetics.trait(a["genome"][i], G_CARRY))
    room = carry - float(a["inv_qty"][i].sum())
    kinds = a["m_kind"][i]
    subjects = a["m_subj"][i]
    values = a["m_val"][i]
    conf = (a["m_conf"][i]
            * np.exp(-DEFAULT_DECAY
                     * np.maximum(0, s.tick - a["m_stamp"][i])))
    prop = (kinds == K_PROP) & (values[:, 0] == P_ENERGY_YIELD)
    w = np.where(prop, conf, 0.0)
    if w.sum() > 0:
        prior = float((w * np.maximum(0, values[:, 1])).sum()
                      / max(w.sum(), 1e-9))
    else:
        prior = float(max(0.0, a["l2_b"][i, P_ENERGY_YIELD]))
    return score_pool_row(s, p, int(i), gamma, eff, room, prior, kinds,
                          subjects, values, conf, float(a["energy"][i]))


def test_heat_chosen_iff_value_exceeds_cost():
    # Case A: strong witnessed-burn belief -> heat mu > 0, heat executes.
    s, p = _esim(seed=1, n=1)
    i = 0
    s.a["x"][i], s.a["y"][i] = 0, 0
    s.a["energy"][i] = 500.0
    fuel = _fuel_cid(p)
    p._learn(i, fuel, 24.0, 1.0)  # witnessed burn benefit, positive target
    assert p._benefit(i, fuel) > 0
    _lump_cell(p, i, fuel, 4.0)
    heats = [m for k, m, _sg in _score_row(s, p, i) if k[0] == "pool_heat"]
    assert heats and max(heats) > 0, heats  # believed return beats true cost
    heats0 = p.heats
    for _t in range(30):
        _lump_cell(p, i, fuel, 4.0)  # reset T + lump each turn
        s.a["energy"][i] = 500.0
        choose(s, np.array([i]))[i]
    assert p.heats > heats0, "high-belief heat never executed"

    # Case B: expensive heat, no witness -> heat mu < 0, heat never executes.
    cfg = WorldConfig(seed=1, width=6, height=5, n_agents=1, max_agents=12,
                      decider="energy")
    s2 = Sim(cfg)
    p2 = enable_pool(s2, heat_cost=30.0)
    s2.a["x"][0], s2.a["y"][0] = 0, 0
    s2.a["energy"][0] = 500.0
    fuel2 = _fuel_cid(p2)
    _lump_cell(p2, 0, fuel2, 4.0)
    heats2 = [m for k, m, _sg in _score_row(s2, p2, 0)
              if k[0] == "pool_heat"]
    assert heats2 and max(heats2) < 0, heats2  # cost beats belief
    for _t in range(30):
        _lump_cell(p2, 0, fuel2, 4.0)
        s2.a["energy"][0] = 500.0
        choose(s2, np.array([0]))
    assert p2.heats == 0, "low-belief heat executed despite negative mu"
