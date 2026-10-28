"""Unit tests for scripts/analyze_events.py using synthetic event lists."""
import json
from pathlib import Path
import pickle
import tempfile
import unittest

from scripts.analyze_events import (
    analyze_events,
    compute_gini,
    compute_hhi,
    determine_verdict,
    extract_loot_amount,
    extract_transfer_parties,
    format_report,
    load_events,
    main,
)


class TestAnalyzeEvents(unittest.TestCase):
    def test_extract_loot_amount(self):
        self.assertEqual(extract_loot_amount(None), 0.0)
        self.assertEqual(extract_loot_amount(15), 15.0)
        self.assertEqual(extract_loot_amount(12.5), 12.5)
        self.assertEqual(extract_loot_amount({"1": 4.0, "2": 6.5}), 10.5)
        self.assertEqual(extract_loot_amount([3.0, 7.0]), 10.0)
        self.assertEqual(extract_loot_amount("invalid"), 0.0)

    def test_compute_gini_and_hhi(self):
        # Empty or single value
        self.assertEqual(compute_gini([]), 0.0)
        self.assertEqual(compute_gini([10.0]), 0.0)
        self.assertEqual(compute_hhi([]), 0.0)

        # Equal distribution: Gini = 0
        self.assertAlmostEqual(compute_gini([5.0, 5.0, 5.0]), 0.0, places=5)
        self.assertAlmostEqual(compute_hhi([5.0, 5.0, 5.0]), 1.0 / 3.0, places=5)

        # Concentrated distribution: 1 has all
        self.assertAlmostEqual(compute_hhi([10.0, 0.0, 0.0]), 1.0, places=5)
        self.assertGreater(compute_gini([0.0, 0.0, 10.0]), 0.6)

    def test_empty_events(self):
        res = analyze_events([])
        self.assertEqual(res["total_events"], 0)
        self.assertEqual(res["total_seizures"], 0)
        self.assertEqual(res["repeat_seize_pairs_count"], 0)
        self.assertEqual(res["loot_concentration"]["total_loot"], 0.0)
        self.assertEqual(res["loot_concentration"]["top_attacker_share"], 0.0)
        self.assertEqual(res["hotspots"]["hotspot_count"], 0)
        self.assertEqual(res["tribute_proxy"]["tribute_count"], 0)
        self.assertEqual(res["verdict"], "no evidence")
        self.assertIn("Verdict: no evidence", res["verdict_line"])

    def test_non_seize_events_only(self):
        events = [
            {"tick": 1, "type": "birth", "agent": 1, "detail": {"parent": 0}},
            {"tick": 5, "type": "react", "agent": 1, "detail": {"reaction": 2}},
            {"tick": 10, "type": "death", "agent": 1, "detail": {"cause": "starve"}},
        ]
        res = analyze_events(events)
        self.assertEqual(res["total_events"], 3)
        self.assertEqual(res["total_seizures"], 0)
        self.assertEqual(res["verdict"], "no evidence")
        self.assertIn("Verdict: no evidence", res["verdict_line"])

    def test_sporadic_seizures_no_institution(self):
        # Distinct pairs, distinct cells, sporadic
        events = [
            {
                "tick": 10,
                "type": "seize",
                "agent": 1,
                "detail": {
                    "attacker": 1,
                    "victim": 2,
                    "cell": 100,
                    "loot": {0: 1.0},
                    "outcome": "success",
                },
            },
            {
                "tick": 20,
                "type": "seize",
                "agent": 3,
                "detail": {
                    "attacker": 3,
                    "victim": 4,
                    "cell": 101,
                    "loot": {0: 1.0},
                    "outcome": "success",
                },
            },
        ]
        res = analyze_events(events)
        self.assertEqual(res["total_seizures"], 2)
        self.assertEqual(res["repeat_seize_pairs_count"], 0)
        self.assertEqual(res["hotspots"]["hotspot_count"], 0)
        self.assertEqual(res["tribute_proxy"]["tribute_count"], 0)
        self.assertEqual(res["verdict"], "no evidence")

    def test_repeat_seize_pairs(self):
        # Attacker 1 attacks Victim 2 twice (below threshold 3)
        # Attacker 3 attacks Victim 4 four times (meets threshold >= 3)
        events = []
        for tick in (10, 20):
            events.append({
                "tick": tick,
                "type": "seize",
                "agent": 1,
                "detail": {
                    "attacker": 1,
                    "victim": 2,
                    "cell": 10 + tick,
                    "loot": {0: 1.0},
                    "outcome": "success",
                },
            })
        for tick in (15, 25, 35, 45):
            events.append({
                "tick": tick,
                "type": "seize",
                "agent": 3,
                "detail": {
                    "attacker": 3,
                    "victim": 4,
                    "cell": 50 + tick,
                    "loot": {0: 2.0},
                    "outcome": "success",
                },
            })

        res = analyze_events(events)
        self.assertEqual(res["repeat_seize_pairs_count"], 1)
        top_pair = res["repeat_seize_pairs"][0]
        self.assertEqual(top_pair["attacker"], 3)
        self.assertEqual(top_pair["victim"], 4)
        self.assertEqual(top_pair["count"], 4)

    def test_loot_concentration(self):
        # 3 attackers, attacker 1 takes 90% of the loot
        events = [
            {
                "tick": 1,
                "type": "seize",
                "agent": 1,
                "detail": {"attacker": 1, "victim": 10, "cell": 1, "loot": {"0": 90.0}},
            },
            {
                "tick": 2,
                "type": "seize",
                "agent": 2,
                "detail": {"attacker": 2, "victim": 11, "cell": 2, "loot": {"0": 5.0}},
            },
            {
                "tick": 3,
                "type": "seize",
                "agent": 3,
                "detail": {"attacker": 3, "victim": 12, "cell": 3, "loot": {"0": 5.0}},
            },
        ]
        res = analyze_events(events)
        loot_res = res["loot_concentration"]
        self.assertAlmostEqual(loot_res["total_loot"], 100.0)
        self.assertEqual(loot_res["top_attacker_id"], 1)
        self.assertAlmostEqual(loot_res["top_attacker_share"], 0.90)
        self.assertGreater(loot_res["gini"], 0.50)
        self.assertGreater(loot_res["hhi"], 0.80)

    def test_hotspots(self):
        # Cell 42 has 3 seizures -> hotspot
        # Cell 99 has 1 seizure -> not a hotspot
        events = [
            {"tick": 1, "type": "seize", "agent": 1, "detail": {"attacker": 1, "victim": 2, "cell": 42}},
            {"tick": 2, "type": "seize", "agent": 3, "detail": {"attacker": 3, "victim": 4, "cell": 42}},
            {"tick": 3, "type": "seize", "agent": 5, "detail": {"attacker": 5, "victim": 6, "cell": 42}},
            {"tick": 4, "type": "seize", "agent": 7, "detail": {"attacker": 7, "victim": 8, "cell": 99}},
        ]
        res = analyze_events(events, hotspot_threshold=2)
        hotspots = res["hotspots"]
        self.assertEqual(hotspots["hotspot_count"], 1)
        self.assertEqual(hotspots["hotspot_cells"][42], 3)
        self.assertNotIn(99, hotspots["hotspot_cells"])
        self.assertEqual(hotspots["max_cell_seizures"], 3)

    def test_extract_transfer_parties(self):
        # Violent event
        seize_ev = {"type": "seize", "detail": {"attacker": 1, "victim": 2}}
        self.assertIsNone(extract_transfer_parties(seize_ev))

        # Event without transfer fields
        death_ev = {"type": "death", "detail": {"cause": "violence"}}
        self.assertIsNone(extract_transfer_parties(death_ev))

        # Transfer event with from / to
        transfer_ev = {
            "type": "transfer",
            "tick": 50,
            "agent": 2,
            "detail": {"from": 2, "to": 1, "qty": 8.5},
        }
        res = extract_transfer_parties(transfer_ev)
        self.assertEqual(res, (2, 1, 8.5))

        # Tribute event using sender / receiver
        tribute_ev = {
            "type": "tribute",
            "tick": 60,
            "detail": {"sender": 5, "receiver": 10, "amount": 12.0},
        }
        res2 = extract_transfer_parties(tribute_ev)
        self.assertEqual(res2, (5, 10, 12.0))

    def test_tribute_proxy_timing_and_direction(self):
        # Case A: Transfer BEFORE seizure is NOT tribute
        events_before = [
            {
                "tick": 10,
                "type": "transfer",
                "detail": {"from": 2, "to": 1, "qty": 5.0},
            },
            {
                "tick": 20,
                "type": "seize",
                "detail": {"attacker": 1, "victim": 2, "cell": 5, "loot": {"0": 2.0}},
            },
        ]
        res_a = analyze_events(events_before)
        self.assertTrue(res_a["tribute_proxy"]["has_transfer_fields"])
        self.assertEqual(res_a["tribute_proxy"]["tribute_count"], 0)

        # Case B: Transfer from attacker to victim is NOT tribute
        events_att_gives = [
            {
                "tick": 10,
                "type": "seize",
                "detail": {"attacker": 1, "victim": 2, "cell": 5, "loot": {"0": 2.0}},
            },
            {
                "tick": 20,
                "type": "transfer",
                "detail": {"from": 1, "to": 2, "qty": 5.0},
            },
        ]
        res_b = analyze_events(events_att_gives)
        self.assertEqual(res_b["tribute_proxy"]["tribute_count"], 0)

        # Case C: Transfer from victim to attacker AFTER seizure IS tribute
        events_tribute = [
            {
                "tick": 10,
                "type": "seize",
                "detail": {"attacker": 1, "victim": 2, "cell": 5, "loot": {"0": 2.0}},
            },
            {
                "tick": 25,
                "type": "transfer",
                "detail": {"from": 2, "to": 1, "qty": 7.0},
            },
        ]
        res_c = analyze_events(events_tribute)
        self.assertTrue(res_c["tribute_proxy"]["has_transfer_fields"])
        self.assertEqual(res_c["tribute_proxy"]["tribute_count"], 1)
        self.assertEqual(res_c["verdict"], "present")
        self.assertIn("Verdict: present", res_c["verdict_line"])

    def test_verdict_transitions(self):
        # 1. 'no evidence': 1 seizure
        v1, line1 = determine_verdict(
            repeat_pairs_count=0,
            top_attacker_share=1.0,
            gini=0.0,
            total_seizures=1,
            hotspot_count=0,
            tribute_count=0,
            unique_attackers=1,
        )
        self.assertEqual(v1, "no evidence")
        self.assertIn("Verdict: no evidence", line1)

        # 2. 'weak': exactly 1 repeat pair, but 0 hotspots and no tribute
        v2, line2 = determine_verdict(
            repeat_pairs_count=1,
            top_attacker_share=0.40,
            gini=0.2,
            total_seizures=3,
            hotspot_count=0,
            tribute_count=0,
            unique_attackers=2,
        )
        self.assertEqual(v2, "weak")
        self.assertIn("Verdict: weak", line2)

        # 3. 'weak': 1 hotspot without repeat pairs
        v3, line3 = determine_verdict(
            repeat_pairs_count=0,
            top_attacker_share=0.30,
            gini=0.1,
            total_seizures=3,
            hotspot_count=1,
            tribute_count=0,
            unique_attackers=3,
        )
        self.assertEqual(v3, "weak")
        self.assertIn("Verdict: weak", line3)

        # 4. 'present': repeat pair + hotspot
        v4, line4 = determine_verdict(
            repeat_pairs_count=1,
            top_attacker_share=0.40,
            gini=0.2,
            total_seizures=4,
            hotspot_count=1,
            tribute_count=0,
            unique_attackers=2,
        )
        self.assertEqual(v4, "present")
        self.assertIn("Verdict: present", line4)

        # 5. 'present': tribute case observed
        v5, line5 = determine_verdict(
            repeat_pairs_count=0,
            top_attacker_share=0.0,
            gini=0.0,
            total_seizures=1,
            hotspot_count=0,
            tribute_count=1,
            unique_attackers=1,
        )
        self.assertEqual(v5, "present")
        self.assertIn("Verdict: present", line5)

        # 6. 'present': multiple repeat pairs
        v6, line6 = determine_verdict(
            repeat_pairs_count=2,
            top_attacker_share=0.5,
            gini=0.3,
            total_seizures=6,
            hotspot_count=0,
            tribute_count=0,
            unique_attackers=2,
        )
        self.assertEqual(v6, "present")
        self.assertIn("Verdict: present", line6)

    def test_format_report(self):
        events = [
            {"tick": 1, "type": "seize", "detail": {"attacker": 10, "victim": 20, "cell": 5, "loot": {"0": 5.0}}},
            {"tick": 2, "type": "seize", "detail": {"attacker": 10, "victim": 20, "cell": 5, "loot": {"0": 5.0}}},
            {"tick": 3, "type": "seize", "detail": {"attacker": 10, "victim": 20, "cell": 5, "loot": {"0": 5.0}}},
        ]
        res = analyze_events(events)
        rep = format_report(res)
        self.assertIn("EMERGENT INSTITUTION EVENT ANALYSIS", rep)
        self.assertIn("Total Seizures: 3", rep)
        self.assertIn("Repeat Seize Pairs: 1", rep)
        self.assertIn("Cell 5: 3 seizures", rep)
        self.assertIn("Verdict: present", rep)

    def test_load_events_json_and_pickle(self):
        sample_events = [
            {"tick": 1, "type": "seize", "agent": 1, "detail": {"attacker": 1, "victim": 2, "cell": 10}},
            {"tick": 2, "type": "birth", "agent": 3, "detail": {"parent": 1}},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "events.json"
            pkl_path = Path(tmpdir) / "events.pkl"

            # Save as JSON list
            with json_path.open("w", encoding="utf-8") as f:
                json.dump(sample_events, f)
            loaded_json = load_events(json_path)
            self.assertEqual(len(loaded_json), 2)
            self.assertEqual(loaded_json[0]["type"], "seize")

            # Save as Pickle list
            with pkl_path.open("wb") as f:
                pickle.dump(sample_events, f)
            loaded_pkl = load_events(pkl_path)
            self.assertEqual(len(loaded_pkl), 2)
            self.assertEqual(loaded_pkl[1]["type"], "birth")

            # Also verify JSON with {"events": [...]} dictionary wrapper
            dict_json_path = Path(tmpdir) / "dict_events.json"
            with dict_json_path.open("w", encoding="utf-8") as f:
                json.dump({"events": sample_events}, f)
            loaded_dict_json = load_events(dict_json_path)
            self.assertEqual(len(loaded_dict_json), 2)

    def test_cli_execution(self):
        sample_events = [
            {"tick": 1, "type": "seize", "agent": 1, "detail": {"attacker": 1, "victim": 2, "cell": 10}},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"
            with file_path.open("w", encoding="utf-8") as f:
                json.dump(sample_events, f)

            # Test text report CLI
            code = main([str(file_path)])
            self.assertEqual(code, 0)

            # Test JSON report CLI
            code_json = main([str(file_path), "--json"])
            self.assertEqual(code_json, 0)

            # Test missing file error handling
            code_missing = main([str(Path(tmpdir) / "nonexistent.json")])
            self.assertEqual(code_missing, 1)


if __name__ == "__main__":
    unittest.main()
