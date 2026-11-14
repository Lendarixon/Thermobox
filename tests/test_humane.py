"""Tests for W13 humane agents: sexual reproduction, kinship, explainable decisions, and lineage labels."""
from __future__ import annotations

import numpy as np

from thermobox import genetics, inventory as inv, sexgen
from thermobox.contracts import A_MATE, N_GENES
from thermobox.godot_bridge import WorldSession


def _make_sexes_session(seed: int = 1, size: str = "small") -> WorldSession:
    return WorldSession.create(
        seed=seed,
        size=size,
        with_player=True,
        flags="matter_effects,modifiers,diurnal,sexes",
    )


def test_parental_investment_shares_from_sexgen():
    sf, sm = sexgen.parental_investment_shares(sexgen.SEX_FEMALE, sexgen.SEX_MALE)
    assert np.isclose(sf + sm, 1.0)
    assert np.isclose(sf, 1.5 / 2.1)
    assert np.isclose(sm, 0.6 / 2.1)


def test_sexual_reproduction_conservation_and_no_fission():
    session = _make_sexes_session(seed=1, size="small")
    sim = session.sim
    soc = next(l for l in sim.layers if hasattr(l, "sex_chr"))
    a = sim.a

    # Pick two agents (female i, male j) and place them in the same cell with surplus mass & energy
    females = [int(k) for k in np.flatnonzero(a["alive"]) if sexgen.determine_sex(soc.sex_chr[k]) == sexgen.SEX_FEMALE and not a["is_player"][k]]
    males = [int(k) for k in np.flatnonzero(a["alive"]) if sexgen.determine_sex(soc.sex_chr[k]) == sexgen.SEX_MALE and not a["is_player"][k]]
    assert females and males
    fi, mi = females[0], males[0]

    # Put fi and mi alone in cell (0, 0)
    a["x"][:] = 5
    a["y"][:] = 5
    a["x"][fi], a["y"][fi] = 0, 0
    a["x"][mi], a["y"][mi] = 0, 0

    # Give fi >= 2 * body_birth so legacy fission WOULD have fired if not disabled
    a["body"][fi] = 3.0 * a["body_birth"][fi]
    a["body"][mi] = 3.0 * a["body_birth"][mi]
    a["energy"][fi] = 200.0 * sim.cfg.base_metab
    a["energy"][mi] = 200.0 * sim.cfg.base_metab

    # Verify solo fission does NOT happen when sexes=True even if body >= 2 * body_birth
    births_before = sim.births
    sim._body_births(occupants={0: [fi]}, actions={})
    assert sim.births == births_before

    # Now test two-parent sexual reproduction via A_MATE
    free_slot = int(np.flatnonzero(~a["alive"] & ~a["is_player"])[0])
    pre_body = a["body"][fi].copy() + a["body"][mi].copy()
    pre_energy = float(a["energy"][fi]) + float(a["energy"][mi])

    def work_for(genome, x, y, energy):
        return float(sim.cfg.base_metab)

    sf, sm = sexgen.parental_investment_shares(sexgen.SEX_FEMALE, sexgen.SEX_MALE)
    ok = genetics.reproduce_body_sexual(
        a, fi, mi, free_slot, sim.rng, sim.tick, sim.cfg,
        sim.body_profiles, sim.body_mass, work_for,
        share_i=sf, share_j=sm,
    )
    assert ok
    assert a["alive"][free_slot]
    post_body = a["body"][fi] + a["body"][mi] + a["body"][free_slot]
    post_energy = float(a["energy"][fi]) + float(a["energy"][mi]) + float(a["energy"][free_slot])
    assert np.allclose(pre_body, post_body, rtol=1e-12, atol=1e-12)
    assert np.isclose(pre_energy, post_energy, rtol=1e-12, atol=1e-12)

    # Anisogamy ratio: female contributed ~5/7 of child_birth, male ~2/7
    child_b = a["body"][free_slot]
    f_contrib = (3.0 * a["body_birth"][fi] - a["body"][fi])
    m_contrib = (3.0 * a["body_birth"][mi] - a["body"][mi])
    pos = child_b > 0
    assert np.allclose(f_contrib[pos] / child_b[pos], sf, rtol=1e-6)
    assert np.allclose(m_contrib[pos] / child_b[pos], sm, rtol=1e-6)


def test_kin_r_three_generations_and_kin_gift():
    pedigree = {
        1: (-1, -1),
        2: (-1, -1),
        3: (-1, -1),
        4: (1, 2),    # child of 1 & 2
        5: (1, 2),    # full sibling of 4
        6: (1, 3),    # half sibling of 4
        7: (4, 3),    # grandchild of 1 & 2
        8: (5, 3),    # cousin of 7 (parents 5 & 4 are full sibs, 3 shared? wait: 3 is parent of both 7 & 8!)
    }
    assert genetics.kin_r(pedigree, 4, 4) == 1.0
    assert np.isclose(genetics.kin_r(pedigree, 1, 4), 0.5)
    assert np.isclose(genetics.kin_r(pedigree, 4, 5), 0.5)
    assert np.isclose(genetics.kin_r(pedigree, 4, 6), 0.25)
    assert np.isclose(genetics.kin_r(pedigree, 1, 7), 0.25)
    assert genetics.kin_r(pedigree, 2, 3) == 0.0

    # Test kin gift (want_qty=0.0) in _clear_market_energy conserves mass
    session = _make_sexes_session(seed=1, size="small")
    session.step(4)
    sim = session.sim
    a = sim.a
    alive = np.flatnonzero(a["alive"] & ~a["is_player"])
    p, j = int(alive[0]), int(alive[1])
    a["x"][p] = a["x"][j]
    a["y"][p] = a["y"][j]
    id_p, id_j = int(a["id"][p]), int(a["id"][j])
    sim.pedigree[id_j] = (id_p, -1)  # j is child of p -> r = 0.5

    cid = int(sim.food_cid)
    a["inv_cid"][p] = -1
    a["inv_qty"][p] = 0.0
    a["inv_cid"][j] = -1
    a["inv_qty"][j] = 0.0
    inv.add(a, p, cid, 4.0, 0.0)
    pre_total = inv.total_qty(a, p, cid) + inv.total_qty(a, j, cid)
    # Give j a deficit; p is full (energy_cap & 2*body_birth)
    a["body"][p] = 2.0 * a["body_birth"][p]
    a["body"][j] = 0.5 * a["body_birth"][j]
    a["energy"][p] = float(getattr(sim, "body_energy_cap", 500.0))
    a["energy"][j] = 50.0 * sim.cfg.base_metab
    sim._snap_dirty = {p, j}

    from thermobox.contracts import A_OFFER
    sim._offers = {p: dict(act=A_OFFER, give_cid=cid, give_qty=1.0, want_cid=cid, want_qty=0.0, target_id=id_j)}
    trades = sim._clear_market_energy([p, j])
    post_total = inv.total_qty(a, p, cid) + inv.total_qty(a, j, cid)
    assert np.isclose(pre_total, post_total, rtol=1e-6)
    assert len(trades) == 1
    assert trades[0].a_qty == 1.0 and trades[0].b_qty == 0.0


def test_decision_trace_and_lineage_labels_in_rpc(tmp_path):
    session = _make_sexes_session(seed=1, size="small")
    session.step(8)

    p_idx = int(session.sim.player)
    ag = session.agent_state(p_idx)
    assert "label" in ag and isinstance(ag["label"], str) and len(ag["label"]) > 0
    assert "parents" in ag and isinstance(ag["parents"], list)
    assert "decision" in ag
    dec = ag["decision"]
    assert dec["tick"] is not None and dec["tick"] >= 0
    assert len(dec["candidates"]) >= 1
    assert dec["chosen"] is not None
    assert "expected_kJ" in dec["chosen"]
    assert "reason" in dec and "limiting_element" in dec["reason"] and "energy_hours" in dec["reason"]

    all_resp = session.agents_all()
    assert all("label" in row and "parents" in row for row in all_resp["agents"])

    # Lineage label determinism & save/load persistence
    aid = ag["id"]
    lbl_before = session.agent_label(aid)
    ckpt = tmp_path / "humane_save.npz"
    session.save(ckpt)
    loaded = WorldSession.load(ckpt)
    assert loaded.agent_label(aid) == lbl_before
