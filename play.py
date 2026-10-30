"""Thermobox realtime player. No pygame dependency is needed for --tui."""
from __future__ import annotations

import argparse
import os


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--agents', type=int, default=1500)
    parser.add_argument('--width', type=int, default=48)
    parser.add_argument('--height', type=int, default=48)
    parser.add_argument('--tui', action='store_true')
    parser.add_argument('--flags', default='', help='world layers to enable (comma list or all): '
                        'geography,modifiers,matter_effects,info_channels,sexes,discovery_metrics,pool,soil,planet,tribes. '
                        'Default: none (stable baseline).')
    parser.add_argument('--headless-test', type=int, metavar='N')
    return parser


def build_game(args, parser=None):
    """World + player controller exactly as the player gets it (also used by scripts/play_accept.py)."""
    parser = parser or build_parser()
    if args.agents < 0 or min(args.width, args.height) < 1:
        parser.error('agents must be nonnegative; dimensions must be positive')
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    from ui.game import Game
    cfg = WorldConfig(seed=args.seed, n_agents=args.agents,
                      width=args.width, height=args.height,
                      max_agents=max(20000, args.agents + 1))
    names = ['geography', 'modifiers', 'matter_effects', 'info_channels', 'sexes', 'discovery_metrics', 'physics', 'pool', 'soil', 'planet', 'tribes']
    all_names = ['geography', 'modifiers', 'matter_effects', 'info_channels', 'sexes', 'discovery_metrics', 'physics']
    for flag in (all_names if args.flags == 'all' else [f for f in args.flags.split(',') if f]):
        if flag not in names:
            parser.error('unknown flag ' + flag)
        setattr(cfg, flag, True)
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
