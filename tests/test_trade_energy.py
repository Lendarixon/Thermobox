"""T2 one-action energy trade (offerer proposes, partner disposes).

Covers: complementary-belief pairs trade via a single OFFER with the
partner's own-belief acceptance gate; a losing partner blocks the trade;
the offerer's valuation reads partner inventories only through
decide_energy._sense_trade_partners (inventory reads raise elsewhere);
goods are conserved and ExchangeAudit.trade records each trade; the legacy
market path is untouched (no proposal keys, legacy resolution).
"""
import numpy as np

from thermobox import inventory as inv_mod
from thermobox import knowledge
from thermobox.contracts import A_ACCEPT, A_OFFER, K_PROP, P_ENERGY_YIELD, WorldConfig
from thermobox.decide_energy import choose
from thermobox.sim import Sim

G, H = 0, 1  # element cids: not edible, so CONSUME stays infeasible


def _pair(seed=7):
    cfg = WorldConfig(seed=seed, width=8, height=8, n_agents=2, max_agents=8)
    cfg.decider = "energy"
    s = Sim(cfg)
    a = s.a
    i, j = 0, 1
    a["x"][j] = a["x"][i]
    a["y"][j] = a["y"][i]
    inv_mod.add(a, i, G, 4.0)
    inv_mod.add(a, j, H, 4.0)
    return s, i, j


def _believe(s, i, cid, value):
    knowledge.mem_write(s.a, i, K_PROP, cid,
                        (P_ENERGY_YIELD, float(value), 0.0), 1.0, s.tick)


def _complementary(s, i, j):
    _believe(s, i, H, 4.0)
    _believe(s, i, G, 0.05)
    _believe(s, j, G, 4.0)
    _believe(s, j, H, 0.05)


def _offer_decision(s, i):
    for _ in range(30):
        d = choose(s, np.array([i]))[i]
        if d["act"] in (A_OFFER, A_ACCEPT) and "give_cid" in d:
            return d
    raise AssertionError("no energy proposal chosen in 30 draws")


def _totals(s, i, j):
    tot = {}
    for k in (i, j):
        for c, q in inv_mod.contents(s.a, k).items():
            tot[c] = tot.get(c, 0.0) + q
    return tot


def test_complementary_pair_trades_and_conserves():
    s, i, j = _pair()
    _complementary(s, i, j)
    before = _totals(s, i, j)
    d = _offer_decision(s, i)
    assert d["give_cid"] == G and d["want_cid"] == H
    assert d["give_qty"] > 0 and d["want_qty"] > 0
    s._offers[i] = dict(d)
    trades = s._clear_market([i, j])
    assert len(trades) == 1
    t = trades[0]
    assert (t.a_cid, t.b_cid) == (G, H) and t.a_qty > 0 and t.b_qty > 0
    assert _totals(s, i, j) == before  # exact conservation, no dust
    s.exchange_audit.trade(t)
    assert s.exchange_audit.received.get(G, 0.0) == t.a_qty
    assert s.exchange_audit.received.get(H, 0.0) == t.b_qty


def test_partner_rejects_when_it_loses():
    s, i, j = _pair()
    _complementary(s, i, j)
    _believe(s, j, G, 0.01)  # partner now values the offered good ~nothing
    _believe(s, j, H, 4.0)  # ... and its own good highly: trade loses for it
    before_i = inv_mod.contents(s.a, i)
    before_j = inv_mod.contents(s.a, j)
    d = _offer_decision(s, i)  # offerer still gains by its own beliefs
    s._offers[i] = dict(d)
    assert s._clear_market([i, j]) == []
    assert inv_mod.contents(s.a, i) == before_i
    assert inv_mod.contents(s.a, j) == before_j


def test_offerer_uses_only_allowed_sensing(monkeypatch):
    s, i, j = _pair()
    _complementary(s, i, j)
    orig_contents, orig_total = inv_mod.contents, inv_mod.total_qty

    def contents(a, k):
        if int(k) == j:
            raise RuntimeError("offerer read partner inventory outside sensing")
        return orig_contents(a, k)

    def total_qty(a, k, cid):
        if int(k) == j:
            raise RuntimeError("offerer read partner inventory outside sensing")
        return orig_total(a, k, cid)

    monkeypatch.setattr(inv_mod, "contents", contents)
    monkeypatch.setattr(inv_mod, "total_qty", total_qty)
    d = _offer_decision(s, i)  # sensing path uses raw arrays only
    assert d["give_cid"] == G and d["want_cid"] == H


def test_legacy_market_path_untouched():
    cfg = WorldConfig(seed=11, width=8, height=8, n_agents=4, max_agents=8)
    s = Sim(cfg)
    assert getattr(s.cfg, "decider", "legacy") == "legacy"
    idx = np.flatnonzero(s.a["alive"])
    for d in s._choose(idx).values():
        assert "give_cid" not in d
    assert isinstance(s._clear_market(idx.tolist()), list)
