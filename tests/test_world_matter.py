"""Tests for thermobox/world_matter.py: MatterLayer."""
from __future__ import annotations

import os
import sys

import numpy as np
import pytest

# Ensure local thermobox package is preferred while allowing fallback to Desktop Thermobox
cur_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if cur_root not in sys.path:
    sys.path.insert(0, cur_root)
desktop_root = r"C:\Users\ninja\Desktop\Thermobox"
if os.path.exists(desktop_root) and desktop_root not in sys.path:
    sys.path.append(desktop_root)

import thermobox
local_tb = os.path.join(cur_root, "thermobox")
if local_tb not in thermobox.__path__:
    thermobox.__path__.insert(0, local_tb)

from thermobox import inventory as inv
from thermobox.contracts import (
    PROP_DIM,
    P_DENSITY,
    P_HARDNESS,
    P_POWER,
    P_STABILITY,
    P_ENERGY_YIELD,
    A_HARVEST,
    A_REST,
    A_STORE,
    WorldConfig,
)
from thermobox.sim import Sim
from thermobox.world_matter import MatterLayer


def _total_system_mass(sim: Sim, layer: MatterLayer) -> float:
    """Compute total mass in agent inventories, ecology, and matter layer."""
    cids = sim.a["inv_cid"]
    valid = cids >= 0
    inv_mass = sum(
        float(sim.chem.mass(int(c))) * float(q)
        for c, q in zip(cids[valid], sim.a["inv_qty"][valid])
    )
    return float(inv_mass + sim.eco.total_mass() + layer.mass_total())


@pytest.fixture
def sim():
    cfg = WorldConfig(n_agents=150, width=24, height=24, max_agents=500, seed=42)
    return Sim(cfg)


@pytest.fixture
def layer(sim):
    return MatterLayer(sim)


# ---------------- 1. Initialization and Shape ----------------


def test_init_layer_dimensions(sim, layer):
    """Layer initializes with name 'matter' and arrays cm_cid[C,4], cm_qty[C,4]."""
    assert layer.name == "matter"
    expected_c = sim.cfg.width * sim.cfg.height
    assert layer.cm_cid.shape == (expected_c, 4)
    assert layer.cm_qty.shape == (expected_c, 4)
    assert layer.cm_cid.dtype == np.int32
    assert layer.cm_qty.dtype == np.float32
    assert (layer.cm_cid == -1).all()
    assert (layer.cm_qty == 0.0).all()
    assert layer.mass_total() == 0.0


# ---------------- 2. Empty / No-Op Case Multipliers Equal 1.0 ----------------


def test_empty_noop_multipliers_equal_one(sim, layer):
    """Empty/no-op case multipliers for move, spoilage, and harvest equal 1.0."""
    # Ensure agent 0 has empty inventory
    inv.remove(sim.a, 0, int(sim.a["inv_cid"][0, 0]), 1e6)
    sim.a["inv_cid"][0, :] = -1
    sim.a["inv_qty"][0, :] = 0.0

    # Move cost multiplier on empty cell with no carried items and 0 load
    move_mult = layer.move_cost_multiplier([0], [0], [0], [5], [5], load=0.0)
    assert len(move_mult) == 1
    assert move_mult[0] == pytest.approx(1.0)

    # Spoilage multiplier with empty inventory
    spoil_mult = layer.spoilage_multiplier([0])
    assert len(spoil_mult) == 1
    assert spoil_mult[0] == pytest.approx(1.0)

    # Harvest multiplier with empty inventory
    harv_mult = layer.harvest_multiplier([0])
    assert len(harv_mult) == 1
    assert harv_mult[0] == pytest.approx(1.0)

    # Empty array input handling
    assert len(layer.move_cost_multiplier([], [], [], [], [], load=0.0)) == 0
    assert len(layer.spoilage_multiplier([])) == 0
    assert len(layer.harvest_multiplier([])) == 0


# ---------------- 3. Hard Dense Matter Lowers Move Multiplier ----------------


def test_hard_dense_matter_lowers_move_multiplier(sim, layer):
    """Hard dense matter in a cell lowers move multiplier vs empty cell."""
    # Find or use a compound with high hardness and density
    c_best = None
    best_score = -1.0
    for c in range(sim.chem.n_compounds):
        p = sim.chem.properties(c)
        score = float(p[P_HARDNESS] * p[P_DENSITY])
        if score > best_score:
            best_score = score
            c_best = c

    assert c_best is not None
    # Deposit road material at destination cell (10, 10)
    dest_cell = 10 * sim.cfg.width + 10
    layer.deposit(dest_cell, c_best, 20.0)

    empty_cell_x, empty_cell_y = 5, 5
    road_cell_x, road_cell_y = 10, 10

    cost_empty = layer.move_cost_multiplier([0], [0], [0], [empty_cell_x], [empty_cell_y], load=0.0)[0]
    cost_road = layer.move_cost_multiplier([0], [0], [0], [road_cell_x], [road_cell_y], load=0.0)[0]

    assert cost_empty == pytest.approx(1.0)
    assert cost_road < cost_empty
    assert cost_road < 1.0


# ---------------- 4. Tool and Container Multipliers ----------------


def test_tool_matter_raises_harvest_multiplier(sim, layer):
    """Carried tool-like matter (high hardness x power) raises harvest multiplier."""
    # Find tool-like compound
    c_tool = max(
        range(sim.chem.n_compounds),
        key=lambda c: sim.chem.properties(c)[P_HARDNESS] * sim.chem.properties(c)[P_POWER],
    )
    inv.add(sim.a, 0, c_tool, 10.0)

    mult = layer.harvest_multiplier([0])[0]
    assert mult > 1.0


def test_stable_matter_lowers_spoilage_multiplier(sim, layer):
    """Carried stable matter lowers spoilage multiplier."""
    # Find stable compound
    c_stable = max(
        range(sim.chem.n_compounds),
        key=lambda c: sim.chem.properties(c)[P_STABILITY],
    )
    inv.add(sim.a, 0, c_stable, 10.0)

    mult = layer.spoilage_multiplier([0])[0]
    assert mult < 1.0


# ---------------- 5. Mass Conservation: Deposit and Pickup ----------------


def test_deposit_and_pickup_conserve_mass(sim, layer):
    """Deposit and pickup conserve mass (agent inventories + eco.total_mass + layer.mass_total)."""
    # Disable decay during pure deposit/pickup test to isolate exchange conservation
    layer.decay_rate = 0.0

    agent = 0
    sim.a["alive"][agent] = True
    sim.a["x"][agent] = 4
    sim.a["y"][agent] = 4
    cell = 4 * sim.cfg.width + 4

    # Select a useful compound with expected effect > 0 (e.g. road or tool compound)
    c_useful = max(
        range(sim.chem.n_compounds),
        key=lambda c: sim.chem.properties(c)[P_HARDNESS] * sim.chem.properties(c)[P_DENSITY],
    )
    inv.add(sim.a, agent, c_useful, 15.0)

    m_initial = _total_system_mass(sim, layer)

    # 1. Agent executes A_STORE -> deposits into cell store
    sim.a["last_action"][agent] = A_STORE
    layer.after_step()

    m_after_store = _total_system_mass(sim, layer)
    assert m_after_store == pytest.approx(m_initial, rel=1e-6)

    # Verify matter deposited into cell store and removed from inventory
    assert layer.cm_cid[cell, 0] == c_useful
    assert layer.cm_qty[cell, 0] == pytest.approx(15.0)
    assert inv.total_qty(sim.a, agent, c_useful) == 0.0

    # 2. Agent executes A_HARVEST -> picks up deposited matter
    sim.a["last_action"][agent] = A_HARVEST
    layer.after_step()

    m_after_harvest = _total_system_mass(sim, layer)
    assert m_after_harvest == pytest.approx(m_initial, rel=1e-6)

    # Verify cell store is cleared and inventory restored
    assert layer.cm_cid[cell, 0] == -1
    assert layer.cm_qty[cell, 0] == pytest.approx(0.0)
    assert inv.total_qty(sim.a, agent, c_useful) == pytest.approx(15.0)


# ---------------- 6. Mass Conservation: Unstable Matter Decay ----------------


def test_unstable_matter_decays_with_mass_conserved(sim, layer):
    """Unstable matter decays to waste via sim.eco.emit with exact mass conservation."""
    layer.decay_rate = 0.05

    # Find compound with stability < 1.0
    c_unstable = min(
        range(sim.chem.n_compounds),
        key=lambda c: sim.chem.properties(c)[P_STABILITY],
    )
    stab = float(sim.chem.properties(c_unstable)[P_STABILITY])
    assert stab < 1.0

    cell = 12 * sim.cfg.width + 12
    initial_qty = 25.0
    layer.deposit(cell, c_unstable, initial_qty)

    m_before = _total_system_mass(sim, layer)
    qty_before = float(layer.cm_qty[cell, 0])

    # Run several decay steps (no agents acting)
    sim.a["last_action"][:] = -1
    for _ in range(5):
        layer.after_step()

    m_after = _total_system_mass(sim, layer)
    qty_after = float(layer.cm_qty[cell, 0])

    # Stored amount decreased
    assert qty_after < qty_before
    # Total mass is strictly conserved (transferred to ecology waste/stock)
    assert m_after == pytest.approx(m_before, rel=1e-6)


# ---------------- 7. State Serialization Roundtrip ----------------


def test_state_dict_roundtrip(sim, layer):
    """Verify state_dict and load_state_dict preserve all layer state."""
    layer.decay_rate = 0.04
    layer.deposit(7, 1, 10.5)
    layer.deposit(20, 3, 5.0)
    layer.traffic[7] = 12.5

    state = layer.state_dict()
    assert isinstance(state, dict)
    assert "cm_cid" in state
    assert "cm_qty" in state
    assert "decay_rate" in state
    assert "traffic" in state

    # Restore into a fresh layer
    fresh_layer = MatterLayer(sim)
    fresh_layer.load_state_dict(state)

    assert np.array_equal(fresh_layer.cm_cid, layer.cm_cid)
    assert np.allclose(fresh_layer.cm_qty, layer.cm_qty)
    assert fresh_layer.mass_total() == pytest.approx(layer.mass_total())
    assert fresh_layer.decay_rate == pytest.approx(layer.decay_rate)
    assert np.allclose(fresh_layer.traffic, layer.traffic)
    assert fresh_layer.metrics() == layer.metrics()


# ---------------- 8. Metrics ----------------


def test_metrics(sim, layer):
    """Verify matter metrics on empty store and populated store."""
    # Empty store metrics
    m_empty = layer.metrics()
    assert m_empty["matter_cells_with_deposit"] == 0
    assert m_empty["matter_deposited_mass"] == 0.0
    assert m_empty["matter_mean_move_multiplier_on_deposits"] == 1.0
    assert "matter_traffic_mass_corr" in m_empty

    # Populate two cells
    layer.deposit(10, 3, 10.0)
    layer.deposit(20, 3, 10.0)

    m_pop = layer.metrics()
    assert m_pop["matter_cells_with_deposit"] == 2
    assert m_pop["matter_deposited_mass"] > 0.0
    assert m_pop["matter_mean_move_multiplier_on_deposits"] < 1.0
    assert "matter_traffic_mass_corr" in m_pop


# ---------------- 9. Affordance Step: Emergent Road Deposits ----------------


def test_affordance_emergent_deposit_in_high_traffic(sim, layer):
    """Agents deposit hard dense mineral when cell has high traffic without explicit A_STORE."""
    layer.decay_rate = 0.0
    agent = 1
    sim.a["alive"][agent] = True
    sim.a["x"][agent] = 8
    sim.a["y"][agent] = 8
    sim.a["last_action"][agent] = A_REST  # NOT A_STORE!
    cell = 8 * sim.cfg.width + 8

    # Set high traffic on this cell
    layer.traffic[cell] = 50.0

    # Give agent hard dense mineral (elem 3)
    c_elem = 3
    inv.add(sim.a, agent, c_elem, 8.0)
    m_initial = _total_system_mass(sim, layer)

    # Agent runs affordance after_step
    layer.after_step()

    # Verify mineral was deposited and mass strictly conserved
    m_after = _total_system_mass(sim, layer)
    assert m_after == pytest.approx(m_initial, rel=1e-6)
    assert layer.cm_qty[cell, 0] > 0.0
    assert layer.cm_cid[cell, 0] == c_elem


def test_affordance_preserves_valuable_food(sim, layer):
    """Agents do not deposit food as road, and pick up deposited food if present."""
    layer.decay_rate = 0.0
    agent = 2
    sim.a["alive"][agent] = True
    sim.a["x"][agent] = 5
    sim.a["y"][agent] = 5
    sim.a["last_action"][agent] = A_REST
    cell = 5 * sim.cfg.width + 5

    # High traffic cell
    layer.traffic[cell] = 40.0

    # Give food to agent (cid 19)
    c_food = int(sim.eco.bio_cids[0])
    inv.add(sim.a, agent, c_food, 8.0)

    # Affordance after_step: food should NOT be deposited as road
    layer.after_step()
    assert inv.total_qty(sim.a, agent, c_food) == pytest.approx(8.0)
    assert layer.cm_qty[cell, 0] == 0.0

    # If food is placed in a cell, agent picks it up
    layer.deposit(cell, c_food, 5.0)
    # Clear some inventory to allow pickup
    inv.remove(sim.a, agent, c_food, 4.0)
    layer.after_step()
    # Stored food in cell should be picked up
    assert layer.cm_qty[cell, 0] < 5.0
