"""Emergent institution event analysis for Thermobox simulation event logs.

This module inspects event logs (such as `Sim.events`) to detect indicators of
emergent predatory or extractive institutions without presuming their existence.

Event Structure:
    In Thermobox (`thermobox/sim.py`), `Sim.events` logs event dictionaries:
    {
        "tick": int,
        "type": str,        # "seize", "death", "birth", "explore", "react", etc.
        "agent": int,       # acting agent id
        "detail": dict,     # specific payload
        ...
    }
    For "seize" events:
        detail = {
            "attacker": int,
            "victim": int,
            "cell": int,
            "loot": dict[int, float],  # {compound_id: quantity}
            "outcome": str             # "success", "repelled", "exhausted"
        }

Indicators Analyzed:
    1. repeat_seize_pairs:
       Pairs of (attacker, victim) where the same attacker seized the same victim
       3 or more times (count >= 3). This captures targeted, persistent predation
       rather than random opportunistic encounters.
    2. per-attacker loot concentration:
       Measures inequality and concentration in loot acquisition across attackers.
       Reports total loot, top attacker share (max_loot / total_loot), Gini
       coefficient, and Herfindahl-Hirschman Index (HHI).
    3. seizure hotspots:
       Spatial concentration of violence. Cells with repeated seizures (count >= 2).
    4. tribute/protection proxy:
       Temporal patterns where an agent seizes a victim at tick t_s, followed by
       a subsequent non-violent transfer from that victim to the attacker at
       tick t_t > t_s. If the event details lack non-violent transfer fields
       (as in standard Sim.events), the absence of sufficient fields is reported
       factually without inventing data.

Verdict Logic:
    A plain-language verdict summarizes whether emergent predatory institutions
    are manifested in the event sequence:

    - 'present':
        Strong evidence of institutionalized extraction or persistent predation.
        Triggered if ANY of the following hold:
        a) At least one tribute/protection proxy case (seizure followed by
           non-violent transfer from victim to attacker: victim -> attacker).
        b) At least two repeat seize pairs (same attacker -> victim >= 3 times).
        c) At least one repeat seize pair AND either at least one seizure hotspot
           OR high loot concentration (top attacker share >= 0.50 with total_seizures >= 3).

    - 'weak':
        Ambiguous, localized, or nascent predatory indicators that do not meet
        the criteria for 'present'.
        Triggered if not 'present' and ANY of the following hold:
        a) Exactly one repeat seize pair without hotspots or concentrated loot.
        b) At least one seizure hotspot (cell with >= 2 seizures).
        c) High loot concentration (top attacker share >= 0.60 or Gini >= 0.60)
           with multiple distinct attackers (>= 2) and seizures (>= 3).

    - 'no evidence':
        Seizures are absent, strictly isolated across unique pairs and cells,
        or sporadic with no repeated pairs, no hotspots, no tribute transfers,
        and no loot concentration.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import pickle
import sys
from typing import Any, Sequence

NON_VIOLENT_TRANSFER_TYPES = {
    "transfer",
    "trade",
    "tribute",
    "gift",
    "give",
    "payment",
    "donate",
    "tribute_payment",
    "non_violent_transfer",
}


def extract_loot_amount(loot_val: Any) -> float:
    """Extract total numerical quantity from a loot field."""
    if loot_val is None:
        return 0.0
    if isinstance(loot_val, dict):
        total = 0.0
        for v in loot_val.values():
            try:
                total += float(v)
            except (ValueError, TypeError):
                continue
        return total
    if isinstance(loot_val, (int, float)):
        return float(loot_val)
    if isinstance(loot_val, (list, tuple)):
        total = 0.0
        for v in loot_val:
            try:
                total += float(v)
            except (ValueError, TypeError):
                continue
        return total
    return 0.0


def extract_transfer_parties(event: dict) -> tuple[int, int, float] | None:
    """Extract (from_agent, to_agent, amount) if event is a non-violent transfer.

    Inspects actual event keys without inventing synthetic fields.
    Returns None if the event is violent (e.g. seize) or lacks sender/receiver info.
    """
    event_type = str(event.get("type", "")).lower()
    if event_type == "seize":
        return None

    detail = event.get("detail", {})
    if not isinstance(detail, dict):
        detail = {}

    from_id = (
        detail.get("from")
        or detail.get("from_id")
        or detail.get("sender")
        or detail.get("giver")
        or detail.get("source")
        or detail.get("agent_from")
    )
    to_id = (
        detail.get("to")
        or detail.get("to_id")
        or detail.get("receiver")
        or detail.get("recipient")
        or detail.get("target")
        or detail.get("agent_to")
    )

    # If sender not in detail, check if agent is the actor and detail specifies recipient
    if from_id is None and to_id is not None:
        agent = event.get("agent")
        if agent is not None:
            from_id = agent

    if from_id is None or to_id is None:
        return None

    try:
        f_int = int(from_id)
        t_int = int(to_id)
    except (ValueError, TypeError):
        return None

    # Amount extraction
    raw_amount = (
        detail.get("amount")
        or detail.get("qty")
        or detail.get("loot")
        or detail.get("value")
    )
    amt = extract_loot_amount(raw_amount)
    if amt <= 0.0:
        amt = 1.0

    return (f_int, t_int, amt)


def compute_gini(values: Sequence[float]) -> float:
    """Compute Gini coefficient for a sequence of non-negative values."""
    cleaned = [float(v) for v in values if float(v) >= 0.0]
    if len(cleaned) < 2:
        return 0.0
    total = sum(cleaned)
    if total <= 1e-12:
        return 0.0
    cleaned.sort()
    n = len(cleaned)
    cum = sum((i + 1) * val for i, val in enumerate(cleaned))
    return float((2.0 * cum - (n + 1) * total) / (n * total))


def compute_hhi(values: Sequence[float]) -> float:
    """Compute Herfindahl-Hirschman Index in [0, 1]."""
    cleaned = [float(v) for v in values if float(v) > 0.0]
    total = sum(cleaned)
    if total <= 1e-12:
        return 0.0
    return sum((v / total) ** 2 for v in cleaned)


def determine_verdict(
    repeat_pairs_count: int,
    top_attacker_share: float,
    gini: float,
    total_seizures: int,
    hotspot_count: int,
    tribute_count: int,
    unique_attackers: int,
) -> tuple[str, str]:
    """Determine verdict string and formatted verdict line."""
    is_present = False
    is_weak = False

    # Check 'present' criteria
    if tribute_count >= 1:
        is_present = True
    elif repeat_pairs_count >= 2:
        is_present = True
    elif repeat_pairs_count >= 1 and (
        hotspot_count >= 1 or (top_attacker_share >= 0.50 and total_seizures >= 3)
    ):
        is_present = True

    # Check 'weak' criteria if not present
    if not is_present:
        if repeat_pairs_count == 1:
            is_weak = True
        elif hotspot_count >= 1:
            is_weak = True
        elif (
            total_seizures >= 3
            and unique_attackers >= 2
            and (top_attacker_share >= 0.60 or gini >= 0.60)
        ):
            is_weak = True

    if is_present:
        verdict = "present"
    elif is_weak:
        verdict = "weak"
    else:
        verdict = "no evidence"

    verdict_line = (
        f"Verdict: {verdict} ("
        f"repeat_pairs={repeat_pairs_count}, "
        f"top_loot_share={top_attacker_share:.2f}, "
        f"hotspots={hotspot_count}, "
        f"tribute_cases={tribute_count})"
    )
    return verdict, verdict_line


def analyze_events(
    events: list[dict],
    hotspot_threshold: int = 2,
    repeat_seize_threshold: int = 3,
) -> dict[str, Any]:
    """Analyze a list of simulation events for emergent institution indicators."""
    total_events = len(events)
    total_seizures = 0

    pair_counts: dict[tuple[int, int], int] = {}
    pair_seizure_ticks: dict[tuple[int, int], list[int]] = {}
    attacker_loot: dict[int, float] = {}
    cell_seizures: dict[int, int] = {}
    transfers: list[dict[str, Any]] = []

    has_transfer_fields = False

    for event in events:
        if not isinstance(event, dict):
            continue

        etype = str(event.get("type", "")).lower()
        tick = int(event.get("tick", 0))
        detail = event.get("detail", {})
        if not isinstance(detail, dict):
            detail = {}

        if etype == "seize":
            total_seizures += 1
            att = detail.get("attacker", event.get("agent"))
            vic = detail.get("victim", detail.get("target_id"))

            if att is not None and vic is not None:
                try:
                    att_id = int(att)
                    vic_id = int(vic)
                    pair = (att_id, vic_id)
                    pair_counts[pair] = pair_counts.get(pair, 0) + 1
                    pair_seizure_ticks.setdefault(pair, []).append(tick)
                except (ValueError, TypeError):
                    att_id = None

            if att is not None:
                try:
                    att_id = int(att)
                    loot_val = detail.get("loot")
                    loot_amt = extract_loot_amount(loot_val)
                    attacker_loot[att_id] = attacker_loot.get(att_id, 0.0) + loot_amt
                except (ValueError, TypeError):
                    pass

            cell = detail.get("cell")
            if cell is not None:
                try:
                    cell_id = int(cell)
                    cell_seizures[cell_id] = cell_seizures.get(cell_id, 0) + 1
                except (ValueError, TypeError):
                    pass

        # Check for non-violent transfer
        transfer_info = extract_transfer_parties(event)
        if transfer_info is not None:
            has_transfer_fields = True
            from_a, to_a, amt = transfer_info
            transfers.append({
                "tick": tick,
                "from": from_a,
                "to": to_a,
                "amount": amt,
            })

    # Indicator 1: Repeat seize pairs
    repeat_pairs_list: list[dict[str, Any]] = []
    for (att, vic), cnt in sorted(pair_counts.items(), key=lambda x: -x[1]):
        if cnt >= repeat_seize_threshold:
            repeat_pairs_list.append({
                "attacker": att,
                "victim": vic,
                "count": cnt,
                "ticks": pair_seizure_ticks.get((att, vic), []),
            })
    repeat_pairs_count = len(repeat_pairs_list)

    # Indicator 2: Loot concentration
    total_loot = sum(attacker_loot.values())
    loot_values = list(attacker_loot.values())
    unique_attackers = len(attacker_loot)
    if total_loot > 0.0 and unique_attackers > 0:
        top_attacker_id, top_attacker_loot = max(attacker_loot.items(), key=lambda x: x[1])
        top_attacker_share = top_attacker_loot / total_loot
    else:
        top_attacker_id = None
        top_attacker_loot = 0.0
        top_attacker_share = 0.0

    gini = compute_gini(loot_values)
    hhi = compute_hhi(loot_values)

    loot_concentration = {
        "total_loot": total_loot,
        "loot_by_attacker": attacker_loot,
        "top_attacker_id": top_attacker_id,
        "top_attacker_loot": top_attacker_loot,
        "top_attacker_share": top_attacker_share,
        "gini": gini,
        "hhi": hhi,
    }

    # Indicator 3: Hotspots
    hotspot_cells = {
        cell: cnt for cell, cnt in cell_seizures.items() if cnt >= hotspot_threshold
    }
    hotspots = {
        "threshold": hotspot_threshold,
        "hotspot_cells": hotspot_cells,
        "hotspot_count": len(hotspot_cells),
        "max_cell_seizures": max(cell_seizures.values(), default=0),
        "total_cells": len(cell_seizures),
    }

    # Indicator 4: Tribute / Protection proxy
    # Seizure (att -> vic at t_s) followed by transfer (vic -> att at t_t > t_s)
    tribute_cases: list[dict[str, Any]] = []
    tribute_pairs_set: set[tuple[int, int]] = set()

    if transfers:
        # Sort transfers chronologically
        sorted_transfers = sorted(transfers, key=lambda x: x["tick"])
        for tr in sorted_transfers:
            t_tick = tr["tick"]
            victim = tr["from"]
            attacker = tr["to"]
            pair = (attacker, victim)
            s_ticks = pair_seizure_ticks.get(pair, [])
            prior_seizures = [t for t in s_ticks if t < t_tick]
            if prior_seizures:
                tribute_cases.append({
                    "attacker": attacker,
                    "victim": victim,
                    "seize_tick": max(prior_seizures),
                    "transfer_tick": t_tick,
                    "amount": tr["amount"],
                })
                tribute_pairs_set.add(pair)

    tribute_proxy = {
        "has_transfer_fields": has_transfer_fields,
        "transfers_found": len(transfers),
        "tribute_cases": tribute_cases,
        "tribute_pairs": [
            {"attacker": a, "victim": v} for a, v in tribute_pairs_set
        ],
        "tribute_count": len(tribute_cases),
        "tribute_pairs_count": len(tribute_pairs_set),
    }

    # Verdict
    verdict, verdict_line = determine_verdict(
        repeat_pairs_count=repeat_pairs_count,
        top_attacker_share=top_attacker_share,
        gini=gini,
        total_seizures=total_seizures,
        hotspot_count=len(hotspot_cells),
        tribute_count=len(tribute_cases),
        unique_attackers=unique_attackers,
    )

    return {
        "total_events": total_events,
        "total_seizures": total_seizures,
        "repeat_seize_pairs": repeat_pairs_list,
        "repeat_seize_pairs_count": repeat_pairs_count,
        "loot_concentration": loot_concentration,
        "hotspots": hotspots,
        "tribute_proxy": tribute_proxy,
        "verdict": verdict,
        "verdict_line": verdict_line,
    }


def format_report(results: dict[str, Any]) -> str:
    """Format analysis results into a human-readable plain text report."""
    lines = [
        "============================================================",
        "             EMERGENT INSTITUTION EVENT ANALYSIS            ",
        "============================================================",
        f"Total Events: {results['total_events']}",
        f"Total Seizures: {results['total_seizures']}",
        "",
        "--- Indicator 1: Repeat Seize Pairs (Attacker -> Victim >= 3) ---",
        f"Repeat Seize Pairs: {results['repeat_seize_pairs_count']}",
    ]
    for pair in results["repeat_seize_pairs"]:
        lines.append(
            f"  * Attacker {pair['attacker']} -> Victim {pair['victim']}: {pair['count']} seizures"
        )
    if not results["repeat_seize_pairs"]:
        lines.append("  (None observed)")

    lines.extend([
        "",
        "--- Indicator 2: Per-Attacker Loot Concentration ---",
        f"Total Loot Seized: {results['loot_concentration']['total_loot']:.2f}",
        f"Active Attackers: {len(results['loot_concentration']['loot_by_attacker'])}",
        f"Top Attacker Loot Share: {results['loot_concentration']['top_attacker_share']:.2%}",
        f"Gini Coefficient: {results['loot_concentration']['gini']:.4f}",
        f"Herfindahl-Hirschman Index (HHI): {results['loot_concentration']['hhi']:.4f}",
        "",
        "--- Indicator 3: Seizure Hotspots (Cells with >= Repeated Seizures) ---",
        f"Hotspot Cells (threshold >= {results['hotspots']['threshold']}): {results['hotspots']['hotspot_count']}",
        f"Max Seizures in a Single Cell: {results['hotspots']['max_cell_seizures']}",
    ])
    for cell, cnt in sorted(
        results["hotspots"]["hotspot_cells"].items(), key=lambda x: -x[1]
    )[:5]:
        lines.append(f"  * Cell {cell}: {cnt} seizures")
    if not results["hotspots"]["hotspot_cells"]:
        lines.append("  (None observed)")

    lines.extend([
        "",
        "--- Indicator 4: Tribute / Protection Proxy ---",
        f"Transfer Fields Present in Detail: {results['tribute_proxy']['has_transfer_fields']}",
        f"Non-Violent Transfers Found: {results['tribute_proxy']['transfers_found']}",
        f"Tribute / Protection Cases: {results['tribute_proxy']['tribute_count']}",
        f"Tribute Pairs: {results['tribute_proxy']['tribute_pairs_count']}",
    ])
    for case in results["tribute_proxy"]["tribute_cases"][:5]:
        lines.append(
            f"  * Victim {case['victim']} -> Attacker {case['attacker']}: "
            f"transferred {case['amount']:.2f} at tick {case['transfer_tick']} "
            f"(seizure at tick {case['seize_tick']})"
        )
    if not results["tribute_proxy"]["tribute_cases"]:
        if not results["tribute_proxy"]["has_transfer_fields"]:
            lines.append("  (No non-violent transfer events with sufficient fields found in event log)")
        else:
            lines.append("  (None observed)")

    lines.extend([
        "",
        "============================================================",
        results["verdict_line"],
        "============================================================",
    ])
    return "\n".join(lines)


def load_events(path: str | Path) -> list[dict]:
    """Load events from a JSON, pickle, or simulation state file."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    # JSON format
    if p.suffix.lower() == ".json":
        with p.open("r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and "events" in data:
                return data["events"]
            raise ValueError(f"JSON in {path} does not contain an event list or 'events' key")

    # Pickle format
    if p.suffix.lower() in (".pkl", ".pickle"):
        with p.open("rb") as f:
            data = pickle.load(f)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and "events" in data:
                return data["events"]
            if hasattr(data, "events"):
                return data.events
            raise ValueError(f"Pickle in {path} does not contain events")

    # Try loading as JSON first, then pickle fallback
    try:
        with p.open("r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and "events" in data:
                return data["events"]
    except Exception:
        pass

    try:
        with p.open("rb") as f:
            data = pickle.load(f)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and "events" in data:
                return data["events"]
            if hasattr(data, "events"):
                return data.events
    except Exception:
        pass

    raise ValueError(f"Could not load events from {path}: unsupported or unrecognized format")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Analyze Thermobox simulation events for emergent-institution indicators."
    )
    parser.add_argument(
        "file",
        nargs="?",
        help="Path to events file (JSON or pickle). If omitted, reads JSON from stdin.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output raw JSON results instead of plain-language report.",
    )
    parser.add_argument(
        "--hotspot-threshold",
        type=int,
        default=2,
        help="Minimum seizures in a cell to count as a hotspot (default: 2).",
    )
    args = parser.parse_args(argv)

    try:
        if args.file:
            events = load_events(args.file)
        else:
            if sys.stdin.isatty():
                parser.print_help()
                return 1
            raw = sys.stdin.read()
            events = json.loads(raw)
            if isinstance(events, dict) and "events" in events:
                events = events["events"]
            if not isinstance(events, list):
                raise ValueError("stdin did not contain a JSON list of events")

        results = analyze_events(events, hotspot_threshold=args.hotspot_threshold)

        if args.json_output:
            print(json.dumps(results, indent=2, default=str))
        else:
            print(format_report(results))
        return 0

    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
