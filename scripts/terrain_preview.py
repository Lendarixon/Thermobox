"""Render a colour PNG preview of a generated thermobox terrain map.

Usage:
    python scripts/terrain_preview.py [seed] [width] [height] [out.png]

Defaults: seed=1, width=96, height=96, out=reports/terrain_seed1.png

Each terrain cell is drawn as a 6x6 pixel block: biome colour underneath,
blue river overlay, grey mountains, plus a legend strip below the map.
Only numpy, pygame and thermobox.terrain are used.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Must be set before pygame imports/initialises SDL.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np  # noqa: E402
import pygame  # noqa: E402

# Make the project root importable when run as a script from anywhere.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from thermobox.terrain import (  # noqa: E402
    BIOME_DESERT,
    BIOME_FOREST,
    BIOME_GRASSLAND,
    BIOME_MOUNTAIN,
    BIOME_NAMES,
    BIOME_OCEAN,
    BIOME_TUNDRA,
    BIOME_WETLAND,
    generate_planet,
)

CELL_SIZE = 6  # pixels per terrain cell
LEGEND_SWATCH = 12  # legend colour chip size in pixels
LEGEND_PAD = 4
LEGEND_HEIGHT = LEGEND_SWATCH + 2 * LEGEND_PAD
RIVER_COLOR = (40, 90, 220)
LEGEND_BG = (25, 25, 30)

# Base biome colours (index by biome id).
BIOME_COLORS = {
    BIOME_OCEAN: (25, 60, 130),
    BIOME_DESERT: (214, 186, 120),
    BIOME_GRASSLAND: (110, 170, 90),
    BIOME_FOREST: (45, 110, 55),
    BIOME_TUNDRA: (180, 190, 185),
    BIOME_MOUNTAIN: (135, 135, 135),
    BIOME_WETLAND: (90, 140, 110),
}


def build_rgb(terrain: dict[str, np.ndarray]) -> np.ndarray:
    """Compose an (height, width, 3) uint8 RGB image from terrain layers."""
    biome = terrain["biome"]
    elevation = terrain["elevation"]
    water = terrain["water"]
    river = terrain["river"]
    h, w = biome.shape

    palette = np.array(
        [BIOME_COLORS[b] for b in range(len(BIOME_NAMES))], dtype=np.float32
    )
    rgb = palette[np.clip(biome, 0, len(BIOME_NAMES) - 1)]  # (h, w, 3)

    # Elevation shading on land: subtle brightening with altitude.
    land = ~water
    shade = (0.85 + 0.30 * np.clip(elevation, 0.0, 1.0))[..., None]
    rgb = np.where(land[..., None], rgb * shade, rgb)

    # River overlay: blend toward blue in proportion to flow accumulation.
    river_alpha = np.clip(river, 0.0, 1.0)[..., None]
    rgb = rgb * (1.0 - river_alpha) + np.asarray(RIVER_COLOR, dtype=np.float32) * river_alpha

    return np.clip(rgb, 0.0, 255.0).astype(np.uint8)


def draw_legend(width_px: int) -> pygame.Surface:
    """Draw a horizontal legend strip: one swatch+label per biome, plus river."""
    legend = pygame.Surface((width_px, LEGEND_HEIGHT))
    legend.fill(LEGEND_BG)
    font = pygame.font.Font(None, 16)
    x = LEGEND_PAD
    y = LEGEND_PAD
    entries = [(BIOME_COLORS[b], name) for b, name in enumerate(BIOME_NAMES)]
    entries.append((RIVER_COLOR, "river"))
    for color, name in entries:
        swatch = pygame.Surface((LEGEND_SWATCH, LEGEND_SWATCH))
        swatch.fill(color)
        legend.blit(swatch, (x, y))
        text = font.render(name, True, (230, 230, 230))
        legend.blit(text, (x + LEGEND_SWATCH + 3, y + (LEGEND_SWATCH - text.get_height()) // 2))
        x += LEGEND_SWATCH + 3 + text.get_width() + 14
    return legend


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a terrain biome preview PNG.")
    parser.add_argument("seed", nargs="?", type=int, default=1, help="RNG seed (default: 1)")
    parser.add_argument("width", nargs="?", type=int, default=96, help="Map width in cells")
    parser.add_argument("height", nargs="?", type=int, default=96, help="Map height in cells")
    parser.add_argument(
        "out", nargs="?", default="reports/terrain_seed1.png", help="Output PNG path"
    )
    args = parser.parse_args(argv)

    if args.width <= 0 or args.height <= 0:
        parser.error("width and height must be positive")

    terrain = generate_planet(args.width, args.height, n_elements=4, rng=args.seed)
    rgb = build_rgb(terrain)

    pygame.init()
    try:
        # surfarray expects (x, y, 3); transpose (h, w, 3) -> (w, h, 3).
        small = pygame.surfarray.make_surface(np.transpose(rgb, (1, 0, 2)))
        scaled = pygame.transform.scale(
            small, (args.width * CELL_SIZE, args.height * CELL_SIZE)
        )

        frame = pygame.Surface((scaled.get_width(), scaled.get_height() + LEGEND_HEIGHT))
        frame.fill(LEGEND_BG)
        frame.blit(scaled, (0, 0))
        frame.blit(draw_legend(frame.get_width()), (0, scaled.get_height()))

        out_path = Path(args.out)
        if out_path.parent != Path("."):
            out_path.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(frame, str(out_path))
    finally:
        pygame.quit()

    print(f"wrote {out_path} ({args.width}x{args.height}, seed={args.seed})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
