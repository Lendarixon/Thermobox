"""World layer providing Earth-like planetary geography and carrying capacity.

Selected when WorldConfig.geography is True AND cfg.width >= 180 and cfg.height >= 90.
"""
from __future__ import annotations

import numpy as np

from thermobox.layers import Layer
from thermobox.planet import (
    generate_earth_like,
    founder_cells as fc_helper,
    neighbors as neighbors_helper,
)


class PlanetLayer(Layer):
    """World layer providing Earth-scale planetary geography, biomes, and carrying capacity."""

    name = "planet"

    def __init__(self, sim):
        super().__init__(sim)
        self.terrain: dict[str, np.ndarray] = {}
        self._deep_water: np.ndarray | None = None
        self._has_land_neighbor: np.ndarray | None = None

    def _precompute(self):
        """Compute deep water mask and land adjacency for fast lookup."""
        if not self.terrain or "water" not in self.terrain:
            self._deep_water = None
            self._has_land_neighbor = None
            return

        water = self.terrain["water"]
        h, w = water.shape
        has_land = np.zeros((h, w), dtype=bool)
        has_land[1:, :] |= ~water[:-1, :]
        has_land[:-1, :] |= ~water[1:, :]
        has_land[:, 1:] |= ~water[:, :-1]
        has_land[:, :-1] |= ~water[:, 1:]
        # Wrap along date line (longitude)
        has_land[:, 0] |= ~water[:, -1]
        has_land[:, -1] |= ~water[:, 0]

        self._has_land_neighbor = has_land
        self._deep_water = water & (~has_land)

    def on_init(self):
        """Generate Earth-like terrain, scale eco.cap by capacity, zero ocean caps, place agents."""
        cfg = self.sim.cfg
        rng = np.random.default_rng(cfg.seed + 1000)
        self.terrain = generate_earth_like(
            width=cfg.width,
            height=cfg.height,
            n_elements=cfg.n_elements,
            rng=rng,
        )
        self._precompute()

        h, w = cfg.height, cfg.width
        n_cells = h * w
        n_elements = cfg.n_elements

        water = self.terrain["water"]
        capacity = self.terrain["capacity"]
        mineral = self.terrain["mineral"]

        cap_flat = capacity.ravel()
        land_mask = ~water.ravel()

        old_cap = self.sim.eco.cap.copy()
        old_stock = self.sim.eco.stock.copy()

        # 1. Scale carrying capacity by the capacity map, NORMALISED so the mean multiplier over productive land is 1
        #    (the raw map averages ~0.17 over land, which made land 3x poorer than the baseline world and starved
        #    founders: measured 2026-10-28, cap/land-cell 81.6 vs 253). Biome contrast is preserved.
        productive = cap_flat[land_mask & (cap_flat > 0)]
        norm = float(productive.mean()) if productive.size else 1.0
        cap_flat = cap_flat / max(norm, 1e-6)
        self.sim.eco.cap *= cap_flat[:, None]

        # 2. Add mineral richness into element caps on land
        minerals_flat = mineral.reshape(n_cells, n_elements)
        self.sim.eco.cap[land_mask] += (minerals_flat[land_mask] * 20.0).astype(np.float32)

        # 3. Ocean cells strictly cap 0 (ocean impassable)
        self.sim.eco.cap[~land_mask] = 0.0

        # 4. Scale stock proportionally, clipped to [0, cap]
        cap_ratio = np.divide(
            self.sim.eco.cap,
            np.maximum(old_cap, 1e-8),
            out=np.zeros_like(self.sim.eco.cap),
            where=old_cap > 0,
        )
        new_stock = old_stock * cap_ratio
        new_stock = np.clip(new_stock, 0.0, self.sim.eco.cap)
        new_stock[~land_mask] = 0.0
        self.sim.eco.stock[:] = new_stock

        # 5. Mass conservation accounting: update eco influx bookkeeping
        delta_stock = self.sim.eco.stock.astype(np.float64) - old_stock.astype(np.float64)
        delta_mass = float(np.sum(delta_stock * self.sim.chem.elem_mass))
        self.sim.eco.influx_total += delta_mass

        # 6. Relocate agents standing on water to nearest land cell
        a = self.sim.a
        alive_mask = a["alive"]
        if np.any(alive_mask):
            agent_x = a["x"][alive_mask]
            agent_y = a["y"][alive_mask]
            on_water = water[agent_y, agent_x]
            if np.any(on_water):
                water_indices = np.flatnonzero(alive_mask)[on_water]
                land_y, land_x = np.nonzero(~water)
                if len(land_y) > 0:
                    wx = a["x"][water_indices][:, None]
                    wy = a["y"][water_indices][:, None]
                    dx = land_x[None, :] - wx
                    dy = land_y[None, :] - wy
                    dist_sq = dx * dx + dy * dy
                    nearest_idx = np.argmin(dist_sq, axis=1)
                    a["x"][water_indices] = land_x[nearest_idx].astype(a["x"].dtype)
                    a["y"][water_indices] = land_y[nearest_idx].astype(a["y"].dtype)

    def passable(self, x, y):
        """bool array: may an agent stand at cell (x, y)? Ocean cells impassable."""
        x_arr = np.atleast_1d(np.asarray(x, dtype=np.int32))
        y_arr = np.atleast_1d(np.asarray(y, dtype=np.int32))
        h, w = self.terrain["elevation"].shape
        in_bounds = (x_arr >= 0) & (x_arr < w) & (y_arr >= 0) & (y_arr < h)
        res = np.zeros(len(x_arr), dtype=bool)
        if "water" in self.terrain:
            water = self.terrain["water"]
            res[in_bounds] = ~water[y_arr[in_bounds], x_arr[in_bounds]]
        else:
            res[in_bounds] = True
        return res

    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load):
        """Multiplier on the energy cost of moving idx from (x0, y0) to (x1, y1).

        Ocean cells are impassable (return inf).
        """
        n = len(idx)
        if n == 0:
            return np.empty(0, dtype=np.float32)

        x0_arr = np.broadcast_to(np.atleast_1d(x0).astype(np.int32), (n,))
        y0_arr = np.broadcast_to(np.atleast_1d(y0).astype(np.int32), (n,))
        x1_arr = np.broadcast_to(np.atleast_1d(x1).astype(np.int32), (n,))
        y1_arr = np.broadcast_to(np.atleast_1d(y1).astype(np.int32), (n,))
        load_arr = np.broadcast_to(np.atleast_1d(load).astype(np.float32), (n,))

        costs = np.empty(n, dtype=np.float32)
        water = self.terrain["water"]
        river = self.terrain["river"]
        coast = self.terrain["coast"]
        roughness = self.terrain["roughness"]
        h, w = water.shape

        for i in range(n):
            xi0, yi0 = int(x0_arr[i]), int(y0_arr[i])
            xi1, yi1 = int(x1_arr[i]), int(y1_arr[i])

            if not (0 <= xi0 < w and 0 <= yi0 < h and 0 <= xi1 < w and 0 <= yi1 < h):
                costs[i] = np.inf
                continue

            if xi0 == xi1 and yi0 == yi1:
                costs[i] = 1.0
                continue

            # Ocean cells impassable
            if water[yi0, xi0] or water[yi1, xi1]:
                costs[i] = np.inf
                continue

            dx = float(xi1 - xi0)
            dy = float(yi1 - yi0)
            dist = float(np.sqrt(dx * dx + dy * dy))

            avg_r = 0.5 * float(roughness[yi0, xi0] + roughness[yi1, xi1])
            riv_val = 0.5 * float(river[yi0, xi0] + river[yi1, xi1])
            cst_val = float(coast[yi0, xi0] or coast[yi1, xi1])
            path_discount = 1.0 / (1.0 + 0.5 * riv_val + 0.3 * cst_val)
            load_penalty = 1.0 + 0.1 * max(0.0, float(load_arr[i])) * avg_r
            costs[i] = float(dist * avg_r * path_discount * load_penalty)

        return costs

    def founder_cells(self, n_bands: int, rng=None) -> np.ndarray:
        """Sample founder band starting cells on land weighted by carrying capacity."""
        if rng is None:
            rng = getattr(self.sim, "rng", None)
        return fc_helper(
            capacity=self.terrain["capacity"],
            n_bands=n_bands,
            water=self.terrain["water"],
            rng=rng,
        )

    def neighbors(self, x: int, y: int, wrap_x: bool = True, diagonals: bool = False) -> list[tuple[int, int]]:
        """Return neighbor cells with optional date line wrapping in x."""
        h, w = self.terrain["elevation"].shape
        return neighbors_helper(x, y, width=w, height=h, wrap_x=wrap_x, diagonals=diagonals)

    def metrics(self) -> dict[str, float]:
        """Summary metrics: planet_land_fraction and planet_capacity_total."""
        if not self.terrain:
            return {
                "planet_land_fraction": 0.0,
                "planet_capacity_total": 0.0,
            }
        water = self.terrain["water"]
        capacity = self.terrain["capacity"]
        return {
            "planet_land_fraction": float(np.mean(~water)),
            "planet_capacity_total": float(np.sum(capacity)),
        }

    def state_dict(self) -> dict:
        """Save terrain arrays."""
        return {
            "terrain": {k: v.copy() for k, v in self.terrain.items()}
        }

    def load_state_dict(self, d: dict):
        """Restore terrain arrays."""
        if "terrain" in d and isinstance(d["terrain"], dict):
            self.terrain = {k: np.array(v, copy=True) for k, v in d["terrain"].items()}
        else:
            self.terrain = {k: np.array(v, copy=True) for k, v in d.items()}
        self._precompute()


def founder_cells(layer_or_terrain, n_bands: int, rng=None) -> np.ndarray:
    """Helper to sample founder band starting cells on land weighted by capacity."""
    if isinstance(layer_or_terrain, PlanetLayer):
        return layer_or_terrain.founder_cells(n_bands, rng)
    if isinstance(layer_or_terrain, dict):
        return fc_helper(
            capacity=layer_or_terrain["capacity"],
            n_bands=n_bands,
            water=layer_or_terrain.get("water"),
            rng=rng,
        )
    return fc_helper(layer_or_terrain, n_bands, rng=rng)


def make_layer(sim) -> Layer | None:
    """Factory: selected when cfg.geography is True AND cfg.width >= 180 and cfg.height >= 90.

    Falls back to GeographyLayer for smaller maps with geography=True.
    """
    cfg = getattr(sim, "cfg", None)
    if cfg is None:
        return None
    if getattr(cfg, "geography", False):
        if getattr(cfg, "width", 0) >= 180 and getattr(cfg, "height", 0) >= 90:
            return PlanetLayer(sim)
        try:
            from thermobox.world_geo import GeographyLayer
            return GeographyLayer(sim)
        except Exception:
            return None
    return None
