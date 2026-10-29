"""Task C2 tests for the energy-based decider.

Truth-boundary note (test b): choose() may legitimately read the same local
sensing _choose uses: sim.chem._features (structural table, _choose:740),
chem.graph via recipe_options (same recipe path _choose:765 takes), the
food_cid scalar, and same-cell agents' genome/inv/last_action/id
(_choose:889-908). Patched to raise: eco.bio, eco.stock, chem.properties,
chem.exergy_value, and the _properties proxy. choose() must still run.
"""
import numpy as np

from thermobox import knowledge
from thermobox.contracts import (
    A_CONSUME, A_HARVEST, A_IDLE, A_MOVE, K_PLACE, N_ACTIONS, WorldConfig,
    G_ASSIM, G_CARRY,
)
from thermobox.decide_energy import choose
from thermobox.sim import Sim


def _tiny(seed=1):
    cfg = WorldConfig(seed=seed, width=8, height=8, n_agents=1, max_agents=8)
    return Sim(cfg)


def _hungry_with_food(s, i=0):
    a = s.a
    a["energy"][i] = 5.0 * float(s.cfg.base_metab)
    a["genome"][i, G_ASSIM] = 255
    a["genome"][i, G_CARRY] = 255
    a["inv_cid"][i, 0] = int(s.food_cid)
    a["inv_qty"][i, 0] = 8.0


def test_default_config_untouched():
    assert WorldConfig().decider == "legacy"
    s = Sim(WorldConfig(seed=3, width=8, height=8, n_agents=4, max_agents=8))
    assert getattr(s.cfg, "decider", "legacy") == "legacy"


def test_no_truth_access():
    s = _tiny()
    idx = np.flatnonzero(s.a["alive"])[:4]

    class _Boom:
        def __getattr__(self, name):
            raise RuntimeError("truth read: %s" % name)

        def __getitem__(self, key):
            raise RuntimeError("truth read")

    s.eco.bio = _Boom()
    s.eco.stock = _Boom()

    def _boom(*a, **k):
        raise RuntimeError("truth read")

    s.chem.properties = _boom
    s.chem.exergy_value = _boom
    s._properties.properties = _boom
    out = choose(s, idx)
    assert len(out) == len(idx)
    assert all(0 <= d["act"] < N_ACTIONS for d in out.values())


def test_hungry_with_food_consumes():
    s = _tiny()
    _hungry_with_food(s)
    idx = np.array([0])
    counts = np.zeros(N_ACTIONS, dtype=int)
    for _ in range(50):
        d = choose(s, idx)[0]
        counts[int(d["act"])] += 1
    assert counts[A_CONSUME] > max(
        counts[a] for a in range(N_ACTIONS) if a != A_CONSUME)


def test_hungry_rich_cell_harvests_over_moves():
    s = _tiny()
    a = s.a
    a["energy"][0] = 5.0 * float(s.cfg.base_metab)
    a["genome"][0, G_ASSIM] = 255
    a["genome"][0, G_CARRY] = 255
    a["inv_cid"][0, :] = -1
    a["inv_qty"][0, :] = 0.0
    cell = int(a["y"][0]) * s.cfg.width + int(a["x"][0])
    knowledge.mem_write(a, 0, K_PLACE, cell, (-1.0, 6.0, 0.0), 1.0, s.tick)
    idx = np.array([0])
    counts = np.zeros(N_ACTIONS, dtype=int)
    for _ in range(50):
        d = choose(s, idx)[0]
        counts[int(d["act"])] += 1
    assert counts[A_HARVEST] > counts[A_MOVE]


def test_structure_matches_legacy():
    s1 = Sim(WorldConfig(seed=11, width=8, height=8, n_agents=4, max_agents=8))
    idx = np.flatnonzero(s1.a["alive"])
    rng_state = s1.rng.bit_generator.state
    snap = {k: v.copy() for k, v in s1.a.items()}
    legacy = s1._choose(idx)
    s1.rng.bit_generator.state = rng_state
    for k, v in snap.items():
        s1.a[k][:] = v
    energy = choose(s1, idx)
    assert set(energy) == set(legacy) == {int(i) for i in idx}

    def schema(d):
        act = int(d["act"])
        assert 0 <= act < N_ACTIONS
        keys = sorted(d.keys())
        if "dir" in d:
            assert len(d["dir"]) == 2 and all(isinstance(v, int) for v in d["dir"])
        if "cid" in d:
            assert isinstance(d["cid"], int)
        if "qty" in d:
            assert isinstance(float(d["qty"]), float)
        if "reaction" in d:
            assert isinstance(int(d["reaction"]), int)
        if "target" in d:
            assert isinstance(d["target"], tuple) and len(d["target"]) == 2
        if "target_id" in d:
            assert isinstance(int(d["target_id"]), int)
        return act, tuple(keys)

    leg_map, en_map = {}, {}
    for d in legacy.values():
        leg_map.setdefault(schema(d)[0], schema(d)[1])
    for d in energy.values():
        en_map.setdefault(schema(d)[0], schema(d)[1])
    for act in set(leg_map) & set(en_map):
        assert leg_map[act] == en_map[act], act
