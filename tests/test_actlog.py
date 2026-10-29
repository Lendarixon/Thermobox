"""Task B2: ActionLogLayer is read-only and counts every decision."""
import hashlib

import numpy as np
import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_actlog import ActionLogLayer, tercile_of


def _state_hash(sim):
    h = hashlib.sha1()
    for k in sorted(sim.a):
        try:
            h.update(sim.a[k].tobytes())
        except Exception:
            pass
    h.update(sim.eco.stock.tobytes())
    return h.hexdigest()


def _run(seed=3, ticks=150, with_layer=False):
    sim = Sim(WorldConfig(seed=seed, width=24, height=24,
                          n_agents=300, max_agents=900))
    layer = None
    if with_layer:
        layer = ActionLogLayer(sim)
        sim.layers.append(layer)  # attach only; sim.py untouched
    for _ in range(ticks):
        sim.step()
    return sim, layer


def test_actlog_hash_matches_no_layer():
    ref, _ = _run(with_layer=False)
    logged, layer = _run(with_layer=True)
    assert layer is not None and layer.name == "actlog"
    assert _state_hash(logged) == _state_hash(ref), (
        "actlog layer changed agent arrays or eco.stock "
        f"(ref={_state_hash(ref)}, layered={_state_hash(logged)})"
    )


def test_actlog_counts_sum_to_decisions():
    sim, layer = _run(ticks=150, with_layer=True)
    assert layer.total_counted() == sim.decisions_total, (
        f"counted {layer.total_counted()} != decisions_total {sim.decisions_total}"
    )
    assert layer.counts.sum() == sim.action_counts.sum()


def _pooled_mean(layer, act: int):
    vals = []
    for t in range(3):
        vals.extend(layer._deltas[(act, t)])
    if not vals:
        return None
    return float(np.mean(np.asarray(vals, dtype=np.float64)))


def test_actlog_consume_beats_idle_rest_move():
    from thermobox.contracts import (
        A_CONSUME, A_IDLE, A_MOVE, A_REST,
    )
    sim, layer = _run(seed=1, ticks=200, with_layer=True)
    m_cons = _pooled_mean(layer, A_CONSUME)
    assert m_cons is not None and np.isfinite(m_cons), "no CONSUME windows logged"
    compared = 0
    for act in (A_IDLE, A_REST, A_MOVE):
        m = _pooled_mean(layer, act)
        if m is None:
            continue
        compared += 1
        assert m_cons > m, (
            f"CONSUME mean dE {m_cons:+.3f} not greater than "
            f"action {act} mean {m:+.3f}"
        )
    assert compared >= 1, "no IDLE/REST/MOVE windows to compare against"


def test_actlog_consume_window_matches_energy_added():
    from thermobox.contracts import A_CONSUME
    sim = Sim(WorldConfig(seed=11, width=8, height=8,
                          n_agents=1, max_agents=8))
    if not hasattr(sim, "_choose") or not hasattr(sim, "_consume"):
        pytest.skip("sim has no action path to force CONSUME")
    sim.decide_period = 1
    layer = ActionLogLayer(sim)
    sim.layers.append(layer)
    slot = int(np.flatnonzero(sim.a["alive"])[0])
    food = int(sim.food_cid)
    # Force CONSUME through the sim's own decision path (step still applies
    # last_action write + _consume + metabolism itself).
    orig_choose = sim._choose

    def forced_choose(idx):
        idx = np.asarray(idx)
        return {int(i): {"act": A_CONSUME, "cid": food, "qty": 8.0}
                for i in idx.tolist()} if len(idx) else {}
    sim._choose = forced_choose
    gains: list[float] = []
    orig_consume = sim._consume

    def wrap_consume(i, d, learn=True):
        before = float(sim.a["energy"][i])
        out = orig_consume(i, d, learn=learn)
        gains.append(float(sim.a["energy"][i]) - before)
        return out
    sim._consume = wrap_consume
    try:
        sim._put(slot, food, 8.0)
        b0 = float(sim.a["energy"][slot])
        sim.step()  # tick 1: forced CONSUME
        assert gains and gains[0] > 1.0, f"no energy added by CONSUME: {gains}"
        sim._put(slot, food, 8.0)
        b1 = float(sim.a["energy"][slot])
        sim.step()  # tick 2: forced CONSUME closes the first window
    finally:
        sim._choose = orig_choose
        sim._consume = orig_consume
    t0 = tercile_of(b0, float(sim.cfg.base_metab))
    deltas = list(layer._deltas[(A_CONSUME, t0)])
    assert len(deltas) >= 1, f"no CONSUME window closed (tercile {t0})"
    # Window spans decision->next decision: gain of tick 1 minus that
    # tick's metabolism (b1 is pre-tick-2 energy, so b1-b0 is exact).
    expected = b1 - b0
    metab = b0 + gains[0] - b1
    assert abs(deltas[0] - expected) < 1e-4, (
        f"window dE {deltas[0]:+.5f} != B1-B0 {expected:+.5f}"
    )
    assert abs(deltas[0] - (gains[0] - metab)) < 1e-4
