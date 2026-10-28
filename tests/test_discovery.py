"""Tests for thermobox.discovery module."""
import numpy as np
import pytest
from thermobox.discovery import DiscoveryTracker, gini_coefficient, VALID_KINDS


def test_gini_coefficient_basic():
    """Test Gini coefficient edge cases and calculation."""
    # Empty or single element
    assert gini_coefficient([]) == 0.0
    assert gini_coefficient([5.0]) == 0.0

    # Perfectly equal distribution
    assert gini_coefficient([2.0, 2.0, 2.0, 2.0]) == 0.0

    # Skewed distribution: 1 agent holds most
    g_skewed = gini_coefficient([1.0, 1.0, 1.0, 100.0])
    assert 0.6 < g_skewed < 1.0

    # Maximum inequality (as n grows)
    g_extreme = gini_coefficient([0.0, 0.0, 0.0, 0.0, 10.0])
    assert np.isclose(g_extreme, 0.8)


def test_gini_behaviour_in_tracker():
    """Test Gini behaviour: equal discoveries vs concentrated discoveries."""
    # Equal discoveries
    t_equal = DiscoveryTracker()
    for agent_id in range(5):
        for c in range(3):
            class_id = f"cls_{agent_id}_{c}"
            t_equal.note_discovery(tick=1, agent_id=agent_id, class_id=class_id, kind="compound")

    snap_equal = t_equal.snapshot(alive_count=5, window=10)
    assert np.isclose(snap_equal["discoverer_concentration"], 0.0)

    # Highly concentrated discoveries
    t_skewed = DiscoveryTracker()
    for c in range(50):
        t_skewed.note_discovery(tick=1, agent_id=0, class_id=f"super_{c}", kind="compound")
    for agent_id in range(1, 5):
        t_skewed.note_discovery(tick=1, agent_id=agent_id, class_id=f"minor_{agent_id}", kind="compound")

    snap_skewed = t_skewed.snapshot(alive_count=5, window=10)
    assert snap_skewed["discoverer_concentration"] > 0.6


def test_invalid_kind_raises():
    """note_discovery must reject invalid kinds."""
    tracker = DiscoveryTracker()
    with pytest.raises(ValueError, match="Invalid discovery kind"):
        tracker.note_discovery(tick=1, agent_id=1, class_id="c1", kind="invalid_kind")

    for valid_kind in VALID_KINDS:
        tracker.note_discovery(tick=1, agent_id=1, class_id=f"c_{valid_kind}", kind=valid_kind)


def test_new_classes_and_first_discoverers_share():
    """Test new_classes_per_capita and first_in_population_discoverers_share."""
    tracker = DiscoveryTracker()
    # Tick 1..10: agent 1 discovers 4 classes, agent 2 discovers 2 classes
    tracker.note_discovery(tick=2, agent_id=1, class_id="c1", kind="compound")
    tracker.note_discovery(tick=3, agent_id=1, class_id="c2", kind="recipe")
    tracker.note_discovery(tick=4, agent_id=2, class_id="c3", kind="route")
    tracker.note_discovery(tick=5, agent_id=2, class_id="c4", kind="trade_pair")
    # Duplicate discovery of existing class_id by agent 3 (not first-in-population)
    tracker.note_discovery(tick=6, agent_id=3, class_id="c1", kind="compound")

    tracker.advance(10)
    snap = tracker.snapshot(alive_count=10, window=10)
    # 4 distinct classes first discovered
    assert snap["new_classes_window"] == 4
    assert np.isclose(snap["new_classes_per_capita"], 4 / 10)
    # Only agents 1 and 2 made first-in-population discoveries (2 out of 10 alive agents)
    assert np.isclose(snap["first_in_population_discoverers_share"], 2 / 10)


def test_adoption_lag_median():
    """Test adoption lag: median ticks between discovery and 3rd adopter."""
    tracker = DiscoveryTracker()

    # Class 1: discovered at tick 10 by agent 0
    tracker.note_discovery(tick=10, agent_id=0, class_id="c1", kind="compound")
    # Adopters for c1:
    tracker.note_adoption(tick=15, agent_id=1, class_id="c1")
    tracker.note_adoption(tick=20, agent_id=2, class_id="c1")
    tracker.note_adoption(tick=25, agent_id=3, class_id="c1")  # 3rd adopter -> lag = 25 - 10 = 15

    # Class 2: discovered at tick 20 by agent 0
    tracker.note_discovery(tick=20, agent_id=0, class_id="c2", kind="recipe")
    # Adopters for c2:
    tracker.note_adoption(tick=30, agent_id=1, class_id="c2")
    tracker.note_adoption(tick=40, agent_id=2, class_id="c2")
    tracker.note_adoption(tick=55, agent_id=3, class_id="c2")  # 3rd adopter -> lag = 55 - 20 = 35

    # Class 3: discovered at tick 25, but only 2 adopters (should not count towards median)
    tracker.note_discovery(tick=25, agent_id=0, class_id="c3", kind="route")
    tracker.note_adoption(tick=30, agent_id=1, class_id="c3")
    tracker.note_adoption(tick=35, agent_id=2, class_id="c3")

    tracker.advance(60)
    snap = tracker.snapshot(alive_count=10, window=60)
    # Median of lags [15, 35] is 25.0
    assert np.isclose(snap["adoption_lag"], 25.0)


def test_price_dispersion_trend():
    """Test slope and last value of cross-cell price CV over time."""
    tracker = DiscoveryTracker()

    # Tick 10: high dispersion between cell 0 and cell 1
    tracker.note_trade(tick=10, cell=0, pair_key="p1", price_ratio=1.0)
    tracker.note_trade(tick=10, cell=1, pair_key="p1", price_ratio=3.0)

    # Tick 20: medium dispersion
    tracker.note_trade(tick=20, cell=0, pair_key="p1", price_ratio=1.5)
    tracker.note_trade(tick=20, cell=1, pair_key="p1", price_ratio=2.5)

    # Tick 30: zero dispersion (equal prices)
    tracker.note_trade(tick=30, cell=0, pair_key="p1", price_ratio=2.0)
    tracker.note_trade(tick=30, cell=1, pair_key="p1", price_ratio=2.0)

    tracker.advance(30)
    slope, last_cv = tracker.price_dispersion_trend()
    assert slope < 0.0  # dispersion is decreasing towards 0
    assert np.isclose(last_cv, 0.0)

    snap = tracker.snapshot(alive_count=10, window=30)
    assert snap["price_dispersion_trend"] == (slope, last_cv)
    assert snap["price_dispersion_last"] == last_cv


def test_arbitrage_share():
    """Test arbitrage_share with agent tracking and spatial price discrepancies."""
    # 1. With agent info: Agent 10 buys in cell 1 below mean and sells in cell 2 above mean
    t_agent = DiscoveryTracker()
    # Baseline trade establishing running mean = 2.0
    t_agent.note_trade(tick=1, cell=0, pair_key="p1", price_ratio=2.0)
    # Agent 10 buys low in cell 1 (price 1.0 < mean 2.0)
    t_agent.note_trade(tick=2, cell=1, pair_key="p1", price_ratio=1.0, agent_id=10)
    # Agent 10 sells high in cell 2 (price 3.0 > mean)
    t_agent.note_trade(tick=3, cell=2, pair_key="p1", price_ratio=3.0, agent_id=10)
    # Another trade at mean not by arbitrageur
    t_agent.note_trade(tick=4, cell=0, pair_key="p1", price_ratio=2.0, agent_id=99)

    t_agent.advance(5)
    # Total trades in window 5: 4 trades. Agent 10's 2 trades are arbitrage trades -> share = 2/4 = 0.5
    snap = t_agent.snapshot(alive_count=10, window=5)
    assert np.isclose(snap["arbitrage_share"], 0.5)

    # 2. Without agent info: cross-cell trades above and below mean
    t_no_agent = DiscoveryTracker()
    t_no_agent.note_trade(tick=1, cell=0, pair_key="p1", price_ratio=1.0)
    t_no_agent.note_trade(tick=1, cell=1, pair_key="p1", price_ratio=3.0)
    t_no_agent.advance(2)
    snap2 = t_no_agent.snapshot(alive_count=10, window=2)
    assert np.isclose(snap2["arbitrage_share"], 1.0)


def test_constant_discovery_low_equilibrium_and_stopped_raises():
    """Test synthetic streams: constant discovery gives low equilibrium index, stopped discovery raises it."""
    tracker = DiscoveryTracker()

    # Phase 1: Constant discovery and price dispersion over 50 ticks
    for tick in range(1, 51):
        # Constant discovery: new compound every tick
        tracker.note_discovery(tick=tick, agent_id=tick % 10, class_id=f"cpd_{tick}", kind="compound")
        # Persistent cross-cell price dispersion
        tracker.note_trade(tick=tick, cell=0, pair_key="good", price_ratio=1.0)
        tracker.note_trade(tick=tick, cell=1, pair_key="good", price_ratio=2.5)
        tracker.advance(tick)

    snap_active = tracker.snapshot(alive_count=100, window=50)
    # With active churn and dispersion, equilibrium index should be low
    assert snap_active["equilibrium_index"] < 0.1

    # Phase 2: Stopped discovery and converged prices for next 50 ticks
    for tick in range(51, 101):
        # No new discoveries! Only identical trades across cells (zero dispersion)
        tracker.note_trade(tick=tick, cell=0, pair_key="good", price_ratio=1.75)
        tracker.note_trade(tick=tick, cell=1, pair_key="good", price_ratio=1.75)
        tracker.advance(tick)

    snap_stopped = tracker.snapshot(alive_count=100, window=50)
    # Stopped discovery and zero dispersion raises equilibrium index to 1.0
    assert snap_stopped["equilibrium_index"] > snap_active["equilibrium_index"]
    assert np.isclose(snap_stopped["equilibrium_index"], 1.0)


def test_determinism():
    """Test that two separate trackers fed the identical stream produce identical results."""
    def run_stream():
        tracker = DiscoveryTracker()
        rng = np.random.default_rng(42)
        for t in range(1, 40):
            if t % 3 == 0:
                tracker.note_discovery(tick=t, agent_id=int(rng.integers(0, 10)), class_id=f"c_{t}", kind="compound")
            if t % 4 == 0:
                tracker.note_adoption(tick=t, agent_id=int(rng.integers(0, 10)), class_id="c_3")
            if t % 2 == 0:
                tracker.note_trade(
                    tick=t,
                    cell=int(rng.integers(0, 4)),
                    pair_key="pair_a",
                    price_ratio=float(rng.uniform(0.5, 2.5)),
                    agent_id=int(rng.integers(0, 10)),
                )
            tracker.advance(t)
        return tracker.snapshot(alive_count=20, window=30)

    snap1 = run_stream()
    snap2 = run_stream()

    assert snap1 == snap2


def test_empty_tracker():
    """Test snapshot on tracker before any events."""
    tracker = DiscoveryTracker()
    snap = tracker.snapshot(alive_count=100, window=10)
    assert snap["new_classes_per_capita"] == 0.0
    assert snap["first_in_population_discoverers_share"] == 0.0
    assert snap["discoverer_concentration"] == 0.0
    assert snap["adoption_lag"] == 0.0
    assert snap["price_dispersion_trend"] == (0.0, 0.0)
    assert snap["arbitrage_share"] == 0.0
    assert snap["equilibrium_index"] == 1.0


def test_alive_count_iterable_and_edge_cases():
    """Test passing alive agents as list/set and 0 alive agents."""
    tracker = DiscoveryTracker()
    tracker.note_discovery(tick=1, agent_id=1, class_id="c1", kind="compound")
    tracker.note_discovery(tick=2, agent_id=2, class_id="c2", kind="recipe")

    # Alive agents passed as list: agent 1 is alive, agent 2 is dead
    snap = tracker.snapshot(alive_count=[1, 3, 4, 5], window=5)
    # 2 new classes in window / 4 alive agents = 0.5
    assert np.isclose(snap["new_classes_per_capita"], 0.5)
    # Only agent 1 of first discoverers {1, 2} is in {1, 3, 4, 5} -> 1/4 = 0.25
    assert np.isclose(snap["first_in_population_discoverers_share"], 0.25)

    # 0 alive count should not raise ZeroDivisionError
    snap_zero = tracker.snapshot(alive_count=0, window=5)
    assert snap_zero["new_classes_per_capita"] == 0.0
    assert snap_zero["first_in_population_discoverers_share"] == 0.0


def test_buyer_seller_explicit_arbitrage():
    """Test note_trade with buyer_id and seller_id positional and keyword."""
    tracker = DiscoveryTracker()
    # Baseline
    tracker.note_trade(1, 0, "pair_x", 10.0)
    # Agent 5 buys in cell 1 low (5.0 < 10.0)
    tracker.note_trade(2, 1, "pair_x", 5.0, buyer_id=5, seller_id=8)
    # Agent 5 sells in cell 2 high (15.0 > 10.0)
    tracker.note_trade(3, 2, "pair_x", 15.0, 9, 5)  # positional buyer=9, seller=5
    tracker.advance(4)

    snap = tracker.snapshot(alive_count=10, window=5)
    # Trades 2 and 3 are arbitrage trades by agent 5
    assert np.isclose(snap["arbitrage_share"], 2 / 3)

