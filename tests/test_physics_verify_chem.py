"""Card H adversarial thermodynamic and temperature-cache checks."""
import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import P_STABILITY, P_TOXICITY


def physical_chem():
    return Chem(1, 8, physics=True)


def test_nearby_temperatures_do_not_share_order_dependent_truth():
    first, fresh = physical_chem(), physical_chem()
    cid = first.intern((1, 1), ((0, 1, 1),))
    cid2 = fresh.intern((1, 1), ((0, 1, 1),))
    first.temperature = 1.0001
    before = first.properties(cid)
    first.temperature = 1.0004
    fresh.temperature = 1.0004
    np.testing.assert_array_equal(first.properties(cid), fresh.properties(cid2))
    assert first.properties(cid)[P_STABILITY] < before[P_STABILITY]
    low = first._reaction({cid: 1}, [1, 1], (), T=1.0001)
    high = first._reaction({cid: 1}, [1, 1], (), T=1.0004)
    assert high.dG < low.dG


def test_physics_truth_never_calls_mlp(monkeypatch):
    chem = physical_chem()
    def forbidden(*args, **kwargs):
        raise AssertionError("physical property truth called the MLP")
    monkeypatch.setattr(chem, "_forward", forbidden)
    assert chem.properties(1)[P_TOXICITY] == 0.0


def test_physical_reactions_close_signed_formation_energy_500_trials():
    chem = physical_chem()
    rng = np.random.default_rng(211)
    pool = list(range(8))
    count = 0
    for _ in range(100):
        for reaction in chem.candidate_reactions(pool, rng):
            chem.temperature = float(rng.uniform(0.2, 5.0))
            reaction = chem._reaction(reaction.consumes,
                                      [c for c, q in reaction.produces.items() for _ in range(q)],
                                      reaction.catalysts)
            energy_in = 100.0 + reaction.barrier
            result = chem.react(dict(reaction.consumes), reaction, energy_in)
            assert result.ok
            np.testing.assert_array_equal(chem._counts(result.consumed), chem._counts(result.produced))
            ein = energy_in + sum(chem.formation_energy(c) * q for c, q in reaction.consumes.items())
            eout = result.released + result.heat + sum(
                chem.formation_energy(c) * q for c, q in reaction.produces.items())
            assert eout == pytest.approx(ein, rel=1e-12, abs=1e-10)
            count += 1
            pool = sorted(set(pool).union(reaction.produces))[:24]
            if count == 500:
                return
    assert count == 500, "reaction generator did not exercise the requested denominator"


@pytest.mark.parametrize("temperature", [0.0, -1.0, np.nan, np.inf])
def test_invalid_physics_temperature_rejected(temperature):
    chem = physical_chem()
    with pytest.raises(ValueError):
        chem.temperature = temperature
