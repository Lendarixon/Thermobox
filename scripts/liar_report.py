"""Thermobox Liar Report: Who is the biggest liar and what did they achieve?

Simulates a world under communication channels and discovery metrics,
tracks deceptive statements in the DeceptionLedger, ranks top liars,
compares their outcomes against matched honest controls, and assesses punishments.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Sequence
import numpy as np

# Ensure workspace root is in sys.path
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.ledger import (
    DeceptionLedger,
    top_liars,
    liar_gain_vs_matched,
    punished_share,
)


def run_report(seed: int, ticks: int, agents: int, out_file: str | None = None) -> dict[str, Any]:
    """Run simulation and generate liar ledger report."""
    cfg = WorldConfig(
        seed=int(seed),
        n_agents=int(agents),
        max_agents=5000,
        info_channels=True,
        discovery_metrics=True,
    )
    sim = Sim(cfg)

    for _ in range(int(ticks)):
        sim.step()

    # Final resolution for unresolved lies up to current tick
    for layer in getattr(sim, "layers", []):
        if hasattr(layer, "resolve_remaining"):
            layer.resolve_remaining()

    # Retrieve ledger
    ledger: Any = None
    for layer in getattr(sim, "layers", []):
        if layer.__class__.__name__ == "DiscoveryLayer":
            ledger = layer.ledger
            break
    if ledger is None:
        for layer in getattr(sim, "layers", []):
            if layer.__class__.__name__ == "InfoLayer":
                ledger = layer.ledger
                break
    if ledger is None and hasattr(sim, "deception_log"):
        ledger = sim.deception_log()

    total_lies = len(ledger) if ledger is not None else 0
    records = ledger.to_array() if hasattr(ledger, "to_array") else (ledger if isinstance(ledger, np.ndarray) else np.array([]))
    believed_share = float(np.mean(records["stored"])) if len(records) > 0 else 0.0

    # Top 10 liars
    top_10 = top_liars(ledger, k=10) if total_lies > 0 else []

    # Lineage info (children count) of top liars
    valid_mask = sim.a["id"] > 0
    parents = sim.a["parent"][valid_mask]
    for liar in top_10:
        sp = liar["speaker"]
        liar["children"] = int(np.sum(parents == sp))

    # Build agent table from sim.a
    agent_ids = sim.a["id"][valid_mask].copy()
    genome = sim.a["genome"][valid_mask].astype(np.float32)
    wealth = (
        sim.a["wealth_peak"][valid_mask].astype(np.float32)
        if "wealth_peak" in sim.a
        else sim.a["energy"][valid_mask].astype(np.float32)
    )
    energy = sim.a["energy"][valid_mask].astype(np.float32)

    agent_table = {
        "id": agent_ids,
        "genome": genome,
        "wealth": wealth,
        "energy": energy,
    }
    outcome_arrays = {"wealth": wealth}

    # Matched comparison for top 5 liars
    matched_all = (
        liar_gain_vs_matched(
            ledger=ledger,
            agent_table=agent_table,
            outcome_arrays=outcome_arrays,
            k=5,
            top_k_liars=None,
            rng=seed,
        )
        if total_lies > 0
        else []
    )
    matched_results = matched_all[:5]

    # Punishment tracking
    dead_ids = set(sim.a["id"][(sim.a["id"] > 0) & (~sim.a["alive"])].tolist())
    seized_ids = set(
        int(e.get("detail", {}).get("victim"))
        for e in getattr(sim, "events", [])
        if e.get("type") == "seize" and "victim" in e.get("detail", {})
    )
    trust_drop_ids: set[int] = set()

    punish = (
        punished_share(
            ledger=ledger,
            trust_drop_arrays=trust_drop_ids,
            seized_ids=seized_ids,
            dead_ids=dead_ids,
        )
        if total_lies > 0
        else None
    )

    # Build report lines for printing and markdown
    lines: list[str] = []
    lines.append("# Thermobox Deception & Liar Ledger Report")
    lines.append("")
    lines.append(f"- **Seed**: {seed}")
    lines.append(f"- **Ticks Simulated**: {ticks}")
    lines.append(f"- **Initial Agents**: {agents}")
    lines.append(f"- **Total Lies Told**: {total_lies}")
    lines.append(f"- **Believed Share**: {believed_share:.2%}")
    lines.append("")

    lines.append("## Top Liars")
    lines.append("")
    if top_10:
        lines.append("| Rank | Speaker ID | Lies Told | Believed Share | Acted Share | Children Count |")
        lines.append("|:---:|:---:|:---:|:---:|:---:|:---:|")
        for rank, liar in enumerate(top_10, start=1):
            lines.append(
                f"| {rank} | {liar['speaker']} | {liar['lies']} | "
                f"{liar['believed_share']:.2%} | {liar['acted_share']:.2%} | {liar['children']} |"
            )
    else:
        lines.append("No deceptive statements recorded.")
    lines.append("")

    lines.append("## Top 5 Liars vs Matched Honest Controls")
    lines.append("")
    if matched_results:
        lines.append("| Speaker ID | Liar Wealth | Matched Honest Mean | Difference | 95% Bootstrap CI | Verdict |")
        lines.append("|:---:|:---:|:---:|:---:|:---:|:---:|")
        for res in matched_results:
            ci_str = f"[{res['ci_lower']:.2f}, {res['ci_upper']:.2f}]"
            lines.append(
                f"| {res['speaker']} | {res['liar_gain']:.2f} | {res['matched_honest_mean_gain']:.2f} | "
                f"{res['diff']:+.2f} | {ci_str} | **{res['verdict']}** |"
            )
    else:
        lines.append("No matched comparison available.")
    lines.append("")

    lines.append("## Punishment Summary")
    lines.append("")
    if punish is not None:
        lines.append(f"- **Overall Punished Share**: {punish.overall:.2%}")
        lines.append(f"- **Trust Drop**: {punish.trust_drop:.2%}")
        lines.append(f"- **Seized**: {punish.seized:.2%}")
        lines.append(f"- **Died**: {punish.dead:.2%}")
    else:
        lines.append("No punishment data available.")
    lines.append("")

    report_text = "\n".join(lines)
    print(report_text)

    if out_file:
        out_path = Path(out_file)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report_text, encoding="utf-8")
        print(f"\nReport written to: {out_file}")

    return {
        "total_lies": total_lies,
        "believed_share": believed_share,
        "top_10": top_10,
        "matched_results": matched_results,
        "punish": punish,
        "report_text": report_text,
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Thermobox Liar Ledger Report")
    parser.add_argument("seed", type=int, help="Random seed")
    parser.add_argument("ticks", type=int, help="Number of ticks to run")
    parser.add_argument("agents", type=int, help="Initial number of agents")
    parser.add_argument("--out", type=str, default=None, help="Output markdown report file path")

    args = parser.parse_args(argv)
    run_report(seed=args.seed, ticks=args.ticks, agents=args.agents, out_file=args.out)


if __name__ == "__main__":
    main()
