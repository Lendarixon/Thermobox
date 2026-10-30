"""Thermobox realtime player. No pygame dependency is needed for --tui."""
from __future__ import annotations

import argparse
import os


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--agents', type=int, default=None,
                        help='agent count (default: carrying capacity; legacy default 1500)')
    parser.add_argument('--size', default='medium', choices=('small', 'medium', 'large'),
                        help='world size for the generated world (small 32x32, medium 48x48, large 64x64)')
    parser.add_argument('--legacy', action='store_true',
                        help='restore the old fixed configuration (1500 agents 48x48, legacy decider, random chemistry)')
    parser.add_argument('--width', type=int, default=None)
    parser.add_argument('--height', type=int, default=None)
    parser.add_argument('--tui', action='store_true')
    parser.add_argument('--flags', default='', help='world layers to enable (comma list or all): '
                        'geography,modifiers,matter_effects,info_channels,sexes,discovery_metrics,pool,soil,planet,tribes. '
                        'Default: none (stable baseline).')
    parser.add_argument('--headless-test', type=int, metavar='N')
    return parser


def build_game(args, parser=None):
    """World + player controller exactly as the player gets it (also used by scripts/play_accept.py)."""
    parser = parser or build_parser()
    if (args.agents is not None and args.agents < 0):
        parser.error('agents must be nonnegative; dimensions must be positive')
    if args.legacy:
        return _build_legacy_game(args, parser)
    from thermobox.worldgen import carrying_capacity, generate_world
    cfg = generate_world(args.seed, args.size)
    if args.width is not None:
        cfg.width = args.width
    if args.height is not None:
        cfg.height = args.height
    if args.width is not None or args.height is not None:
        for v in (cfg.width, cfg.height):
            if v < 1:
                parser.error('agents must be nonnegative; dimensions must be positive')
        if args.agents is None:
            # Same founders policy as generate_world: declared cohort, capped by the physical capacity.
            from thermobox.worldgen import FOUNDERS, MAX_AGENTS_PER_FOUNDER
            predicted = int(carrying_capacity(cfg)['predicted'])
            cfg.n_agents = min(FOUNDERS[args.size], predicted)
            cfg.max_agents = max(MAX_AGENTS_PER_FOUNDER * int(cfg.n_agents), int(cfg.n_agents) + 1)
    if args.agents is not None:
        cfg.n_agents = args.agents
        cfg.max_agents = max(4 * int(cfg.n_agents), int(cfg.n_agents) + 1)
    _apply_flags(cfg, args, parser)
    from thermobox.sim import Sim
    from ui.game import Game
    return Game(Sim(cfg, thermodynamics=cfg.thermodynamics))


def _apply_flags(cfg, args, parser):
    names = ['geography', 'modifiers', 'matter_effects', 'info_channels', 'sexes', 'discovery_metrics', 'physics', 'pool', 'soil', 'planet', 'tribes']
    all_names = ['geography', 'modifiers', 'matter_effects', 'info_channels', 'sexes', 'discovery_metrics', 'physics']
    for flag in (all_names if args.flags == 'all' else [f for f in args.flags.split(',') if f]):
        if flag not in names:
            parser.error('unknown flag ' + flag)
        setattr(cfg, flag, True)


def _build_legacy_game(args, parser):
    """Old fixed configuration: 1500 agents 48x48, legacy decider, random chemistry."""
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    from ui.game import Game
    n_agents = 1500 if args.agents is None else args.agents
    width = 48 if args.width is None else args.width
    height = 48 if args.height is None else args.height
    if min(width, height) < 1:
        parser.error('agents must be nonnegative; dimensions must be positive')
    cfg = WorldConfig(seed=args.seed, n_agents=n_agents,
                      width=width, height=height,
                      max_agents=max(20000, n_agents + 1))
    _apply_flags(cfg, args, parser)
    return Game(Sim(cfg))


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.headless_test is not None and args.headless_test < 1:
        parser.error('--headless-test must be positive')
    if args.headless_test is not None:
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
    os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
    game = build_game(args, parser)
    if args.headless_test is None:
        game.welcome()
    if args.tui:
        from ui.tui import run
        run(game, max_frames=args.headless_test)
    else:
        from ui.window import run
        run(game, max_frames=args.headless_test,
            realtime=args.headless_test is None)
    if args.headless_test is not None:
        print('Headless UI: %d frames, tick %d' % (args.headless_test, game.sim.tick))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
