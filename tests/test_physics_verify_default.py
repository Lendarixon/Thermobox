"""Physics-off execution isolation, without git/stash or a stale golden hash."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def test_physics_off_60_ticks_same_bytes_and_no_physics_execution():
    cfg = dict(seed=1, width=8, height=8, n_agents=12, max_agents=24)
    first_config, second_config = WorldConfig(**cfg), WorldConfig(**cfg)
    assert not getattr(first_config, "physics", False)
    second_config.physics = False
    repo = Path(__file__).resolve().parents[1]
    executed = set()
    previous = sys.getprofile()

    def audit(frame, event, arg):
        if event == "call":
            filename = Path(frame.f_code.co_filename).resolve()
            if (filename.is_relative_to(repo / "thermobox" / "physics")
                    or filename == repo / "thermobox" / "world_phys.py"):
                executed.add(str(filename))

    # Include constructors: even a briefly constructed/unused physics object
    # is a forbidden path when the flag is disabled.
    try:
        sys.setprofile(audit)
        first = Sim(first_config)
        for _ in range(60):
            first.step()
        second = Sim(second_config)
        for _ in range(60):
            second.step()
    finally:
        sys.setprofile(previous)
    assert not executed, sorted(executed)
    first_bytes = json.dumps(first.metrics.history, sort_keys=True).encode("ascii")
    second_bytes = json.dumps(second.metrics.history, sort_keys=True).encode("ascii")
    first_hash = hashlib.sha256(first_bytes).hexdigest()
    second_hash = hashlib.sha256(second_bytes).hexdigest()
    assert first_hash == second_hash
    assert first_bytes == second_bytes
    for key in first.a:
        np.testing.assert_array_equal(first.a[key], second.a[key])
    np.testing.assert_array_equal(first.eco.stock, second.eco.stock)
