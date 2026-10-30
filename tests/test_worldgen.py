"""World generator acceptance: determinism, sizes, capacity, play wiring."""
import dataclasses

from thermobox import worldgen
from thermobox.worldgen import SIZES, carrying_capacity, generate_world


def test_determinism():
    a = generate_world(3, "medium")
    b = generate_world(3, "medium")
    assert dataclasses.asdict(a) == dataclasses.asdict(b)


def test_seed_changes_world():
    a = generate_world(1, "medium")
    b = generate_world(2, "medium")
    assert dataclasses.asdict(a) != dataclasses.asdict(b)


def test_sizes():
    for size, (w, h) in SIZES.items():
        cfg = generate_world(1, size)
        assert (cfg.width, cfg.height) == (w, h)
    assert SIZES == {"small": (32, 32), "medium": (48, 48), "large": (64, 64)}


def test_default_physics():
    cfg = generate_world(1, "medium")
    assert cfg.decider == "energy"
    assert cfg.chem_elements == "real"
    assert cfg.chem_canonical == "fast"
    assert cfg.n_elements == 9
    assert cfg.geography is True


def test_overrides():
    cfg = generate_world(1, "small", geography=False)
    assert cfg.geography is False
    assert (cfg.width, cfg.height) == (32, 32)
    custom = generate_world(1, "medium", n_agents=42)
    assert custom.n_agents == 42
    assert custom.max_agents >= 4 * 42
    try:
        generate_world(1, "medium", no_such_field=True)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown override must fail")


def test_capacity_positive_and_headroom():
    cfg = generate_world(2, "medium")
    info = carrying_capacity(cfg)
    assert info["predicted"] > 0
    assert info["predicted"] == cfg.n_agents
    assert cfg.max_agents >= 4 * info["predicted"]
    assert info["n_hab_cells"] > 0
    assert info["food_exergy"] > 0
    assert info["food_energy_flux"] > 0
    assert info["raw_flux_agents"] > info["predicted"]


def test_capacity_deterministic():
    cfg = generate_world(4, "medium")
    assert carrying_capacity(cfg) == carrying_capacity(cfg)


def test_play_build_game_uses_generator():
    import play
    parser = play.build_parser()
    args = parser.parse_args([])
    game = play.build_game(args, parser)
    cfg = game.sim.cfg
    assert cfg.decider == "energy"
    assert cfg.geography is True
    assert (cfg.width, cfg.height) == (48, 48)
    expected = carrying_capacity(cfg)["predicted"]
    assert cfg.n_agents == expected
    assert cfg.max_agents >= 4 * expected


def test_play_size_and_agents_override():
    import play
    parser = play.build_parser()
    game = play.build_game(parser.parse_args(["--size", "small"]), parser)
    assert (game.sim.cfg.width, game.sim.cfg.height) == (32, 32)
    game2 = play.build_game(parser.parse_args(["--agents", "123"]), parser)
    assert game2.sim.cfg.n_agents == 123


def test_play_legacy_restores_old_config():
    import play
    parser = play.build_parser()
    game = play.build_game(parser.parse_args(["--legacy"]), parser)
    cfg = game.sim.cfg
    assert cfg.n_agents == 1500
    assert (cfg.width, cfg.height) == (48, 48)
    assert cfg.decider == "legacy"
    assert cfg.chem_elements == "random"
    assert cfg.geography is False
