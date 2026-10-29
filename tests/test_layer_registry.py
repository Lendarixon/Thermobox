"""Layer registry tests: pool/soil/planet/tribes flags build via _build_layers."""
import importlib

import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def _tiny_cfg(**kw):
    return WorldConfig(seed=1, width=8, height=8, n_agents=0, max_agents=8, **kw)


def test_default_builds_no_layers():
    sim = Sim(_tiny_cfg())
    assert sim.layers == []


def test_pool_flag_builds_pool_layer():
    from thermobox.world_pool import PoolLayer
    sim = Sim(_tiny_cfg(pool=True))
    assert len(sim.layers) == 1
    assert isinstance(sim.layers[0], PoolLayer)


def test_soil_flag_builds_soil_layer():
    from thermobox.world_soil import SoilLayer
    sim = Sim(_tiny_cfg(soil=True))
    assert len(sim.layers) == 1
    assert isinstance(sim.layers[0], SoilLayer)


def test_planet_flag_builds_planet_layer():
    from thermobox.world_planet import PlanetLayer
    sim = Sim(_tiny_cfg(planet=True))
    assert len(sim.layers) == 1
    assert isinstance(sim.layers[0], PlanetLayer)


def test_tribes_flag_builds_tribe_layer():
    from thermobox.world_tribes import TribeLayer
    sim = Sim(_tiny_cfg(tribes=True))
    assert len(sim.layers) == 1
    assert isinstance(sim.layers[0], TribeLayer)


def test_broken_layer_flag_raises(monkeypatch):
    real_import = importlib.import_module

    def fake(name, package=None):
        if isinstance(name, str) and "world_pool" in name:
            raise ImportError("blocked for test")
        return real_import(name, package=package)

    monkeypatch.setattr(importlib, "import_module", fake)
    with pytest.raises(ImportError):
        Sim(_tiny_cfg(pool=True))
