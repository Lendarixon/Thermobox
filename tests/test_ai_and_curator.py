"""Tests for embedded Neural Decide-Model (neural_curator) and Pluggable AI Director."""
from __future__ import annotations

from thermobox import neural_curator, terrain
from thermobox.ai_director import AIDirector
from thermobox.godot_bridge import WorldSession


def test_neural_curator_score_and_curate():
    tr = terrain.generate_planet(32, 32, rng=1)
    pl = terrain.planet_for(1, 32, 32, tr["elevation"], tr["water"], tr["river"], tr.get("coast"))
    sc = neural_curator.score_world(pl, tr)
    for k in ("overall", "habitability", "drama", "economy"):
        assert 0.0 <= float(sc[k]) <= 100.0
    assert sc["verdict"] in ("prime", "viable", "harsh")

    cur = neural_curator.curate_best_seed(base_seed=1, n_candidates=4, size="small")
    assert len(cur["candidates"]) == 4
    assert cur["best_seed"] == cur["candidates"][0]["seed"]

    beat = neural_curator.select_narrative_beat({
        "alive": 40,
        "trades_total": 5,
        "deaths": 30,
        "max_generation": 1,
        "limiting_element": "P",
        "mean_energy": 2.0,
    })
    assert beat["beat_id"] in neural_curator.BEATS
    assert 0.0 < beat["confidence"] <= 1.0


def test_ai_director_offline_and_fallback():
    d = AIDirector()
    d.configure({"backend": "offline", "lang": "ru"})
    meta = {"seed": 7, "star_T_eff_K": 5800, "mean_T_K": 286, "solvent": "H2O", "life_element": "C", "limiting_element": "P"}
    sc = {"overall": 78.5, "habitability": 82.0, "drama": 71.0, "economy": 75.0, "verdict": "prime"}
    lore = d.generate_genesis_lore(meta, sc, mode="rpg")
    assert lore["source"] == "offline"
    assert lore["planet_name"]
    assert lore["quest_title"]

    # GGUF fallback when runtime missing must return offline content + informative error
    d.configure({"backend": "gguf", "gguf_path": "nonexistent.gguf", "lang": "en"})
    ch = d.generate_chapter(meta, sc, {"alive": 90, "trades_total": 30, "deaths": 4, "max_generation": 2}, [], mode="steward")
    assert ch["source"] == "offline"
    assert ch["error"]


def test_bridge_ai_rpcs():
    session = WorldSession.create(seed=1, size="small", flags="matter_effects,modifiers")
    r_cfg = session.rpc({"cmd": "ai_configure", "backend": "offline", "lang": "en"})
    assert r_cfg["ok"] is True and r_cfg["data"]["configured"] is True

    r_lore = session.rpc({"cmd": "ai_lore", "refresh": False, "mode": "steward"})
    assert r_lore["ok"] is True
    assert r_lore["data"]["planet_name"]
    assert "overall" in r_lore["data"]["neural_score"]

    r_ch = session.rpc({"cmd": "ai_lore", "refresh": True, "mode": "steward"})
    assert r_ch["ok"] is True
    assert r_ch["data"]["quest_title"]

    r_cur = session.rpc({"cmd": "curate_world", "base_seed": 1, "n_candidates": 3, "size": "small"})
    assert r_cur["ok"] is True
    assert len(r_cur["data"]["candidates"]) == 3
