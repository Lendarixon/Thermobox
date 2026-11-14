"""Named world presets for Thermobox development and tests.

A preset is DATA, not a law: it names a seed (and the world size / feature flags
the seed was measured with). Nothing here changes a coefficient, threshold or
rule of the simulation — the physics, chemistry and economy of a preset world are
exactly the shared ones in `thermobox/`.

`reference` was chosen by measurement, not by tuning: see
`docs/night_1114/W6_sweep.md` (criterion, written before the run),
`docs/night_1114/W6_sweep.csv` (every seed's metrics) and
`docs/night_1114/W6_report.md` (why this seed).
"""
from __future__ import annotations

from typing import Any

#: Default feature flags — the same set `scripts/godot_server.py` runs with.
SERVER_FLAGS: tuple[str, ...] = ("matter_effects", "modifiers")

PRESETS: dict[str, dict[str, Any]] = {
    "reference": {
        "seed": 1,
        "size": "small",
        "flags": list(SERVER_FLAGS),
        "notes": (
            "Reference development world (W6 sweep, 1500 ticks, size small, "
            "flags matter_effects,modifiers). Chosen by the pre-registered criterion in "
            "docs/night_1114/W6_sweep.md: no crash, ledger closed, then life diversity "
            "(generations, population neither extinct nor at the cap, trades that reduce "
            "both partners' body deficits, many occupied cells, deaths from causes other "
            "than starvation). See docs/night_1114/W6_report.md."
        ),
    },
}


def preset_args(name: str = "reference") -> dict[str, Any]:
    """Return a copy of preset `name` as keyword arguments for `WorldSession.create`.

    The returned dict uses the bridge's own argument names (`seed`, `size`, `flags`),
    so it can be splatted directly::

        from thermobox.presets import preset_args
        session = WorldSession.create(**preset_args("reference"))

    `flags` is a list of flag tokens: `WorldSession.create` accepts a list as well as
    the comma-separated string `scripts/godot_server.py --flags` takes. For the CLI::

        python scripts/godot_server.py --seed 2 --size small --flags matter_effects,modifiers
    """
    try:
        preset = PRESETS[str(name)]
    except KeyError:
        raise KeyError(f"unknown preset {name!r}; known: {sorted(PRESETS)}") from None
    return {
        "seed": int(preset["seed"]),
        "size": str(preset.get("size", "small")),
        "flags": [str(f) for f in (preset.get("flags") or [])],
    }
