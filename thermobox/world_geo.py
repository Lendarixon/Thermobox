"""Geography world layer for Thermobox.

Procedural planetary terrain drives cell capacity, roughness, mineral richness,
passability, and movement cost.
"""
from __future__ import annotations

import numpy as np

from thermobox.layers import Layer
from thermobox.terrain import (
    generate_planet,
    movement_base_cost,
    BIOME_OCEAN,
    BIOME_DESERT,
    BIOME_GRASSLAND,
    BIOME_FOREST,
    BIOME_TUNDRA,
    BIOME_MOUNTAIN,
    BIOME_WETLAND,
)


class GeographyLayer(Layer):
    """World layer providing planetary terrain, hydrology, biomes, and geology."""

    name = "geography"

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

        self._has_land_neighbor = has_land
        self._deep_water = water & (~has_land)

    def on_init(self):
        """Generate terrain, scale carrying capacity and minerals, place agents on land."""
        cfg = self.sim.cfg
        rng = np.random.default_rng(cfg.seed + 1000)
        self.terrain = generate_planet(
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
        biome = self.terrain["biome"]
        temperature = self.terrain["temperature"]
        moisture = self.terrain["moisture"]
        mineral = self.terrain["mineral"]

        # 1. Habitability factor based on biome, moisture, temperature
        biome_hab_map = {
            BIOME_OCEAN: 0.0,
            BIOME_DESERT: 0.35,
            BIOME_GRASSLAND: 1.0,
            BIOME_FOREST: 1.25,
            BIOME_TUNDRA: 0.45,
            BIOME_MOUNTAIN: 0.4,
            BIOME_WETLAND: 1.1,
        }
        b_hab = np.ones((h, w), dtype=np.float32)
        for b_id, factor in biome_hab_map.items():
            b_hab[biome == b_id] = factor

        m_hab = 0.4 + 0.6 * moisture
        t_hab = np.clip(1.0 - 1.5 * ((temperature - 0.5) ** 2), 0.25, 1.0).astype(np.float32)
        habitability = (b_hab * m_hab * t_hab).astype(np.float32)
        habitability[water] = 0.0

        hab_flat = habitability.ravel()
        land_mask = ~water.ravel()

        old_cap = self.sim.eco.cap.copy()
        old_stock = self.sim.eco.stock.copy()

        # 2. Scale sim.eco.cap in place by habitability
        self.sim.eco.cap *= hab_flat[:, None]

        # 3. Add mineral richness into element caps so rare elements concentrate in ore regions
        minerals_flat = mineral.reshape(n_cells, n_elements)
        self.sim.eco.cap[land_mask] += (minerals_flat[land_mask] * 20.0).astype(np.float32)

        # Enforce ocean cells have cap strictly 0
        self.sim.eco.cap[~land_mask] = 0.0

        # 4. Keep stock <= cap, stock proportional, no negative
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

        # 5. Mass accounting: adjust sim.eco's influx bookkeeping so ledger mass drift < 1e-3
        delta_stock = self.sim.eco.stock.astype(np.float64) - old_stock.astype(np.float64)
        delta_mass = float(np.sum(delta_stock * self.sim.chem.elem_mass))
        self.sim.eco.influx_total += delta_mass

        # 6. Move agents standing on water cells to nearest land cell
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
        """bool array: may an agent stand at cell (x,y)? False on deep water."""
        x_arr = np.atleast_1d(np.asarray(x, dtype=np.int32))
        y_arr = np.atleast_1d(np.asarray(y, dtype=np.int32))
        h, w = self.terrain["elevation"].shape
        in_bounds = (x_arr >= 0) & (x_arr < w) & (y_arr >= 0) & (y_arr < h)
        res = np.zeros(len(x_arr), dtype=bool)
        if self._deep_water is not None:
            res[in_bounds] = ~self._deep_water[y_arr[in_bounds], x_arr[in_bounds]]
        else:
            res[in_bounds] = True
        return res

    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load):
        """Multiplier on the energy cost of moving idx from (x0,y0) to (x1,y1) carrying load."""
        n = len(idx)
        if n == 0:
            return np.empty(0, dtype=np.float32)

        x0_arr = np.broadcast_to(np.atleast_1d(x0).astype(np.int32), (n,))
        y0_arr = np.broadcast_to(np.atleast_1d(y0).astype(np.int32), (n,))
        x1_arr = np.broadcast_to(np.atleast_1d(x1).astype(np.int32), (n,))
        y1_arr = np.broadcast_to(np.atleast_1d(y1).astype(np.int32), (n,))
        load_arr = np.broadcast_to(np.atleast_1d(load).astype(np.float32), (n,))

        costs = np.empty(n, dtype=np.float32)
        river = self.terrain["river"]
        coast = self.terrain["coast"]
        roughness = self.terrain["roughness"]

        for i in range(n):
            c = movement_base_cost(
                self.terrain,
                int(x0_arr[i]),
                int(y0_arr[i]),
                int(x1_arr[i]),
                int(y1_arr[i]),
            )
            if np.isinf(c):
                costs[i] = np.inf
            elif c == 0.0:
                costs[i] = 1.0
            else:
                xi0, yi0 = int(x0_arr[i]), int(y0_arr[i])
                xi1, yi1 = int(x1_arr[i]), int(y1_arr[i])
                avg_r = 0.5 * float(roughness[yi0, xi0] + roughness[yi1, xi1])
                riv_val = 0.5 * float(river[yi0, xi0] + river[yi1, xi1])
                cst_val = float(coast[yi0, xi0] or coast[yi1, xi1])
                path_discount = 1.0 / (1.0 + 0.5 * riv_val + 0.3 * cst_val)
                load_penalty = 1.0 + 0.1 * max(0.0, float(load_arr[i])) * avg_r
                costs[i] = float(c * path_discount * load_penalty)

        return costs

    def metrics(self):
        """Summary metrics for the geography layer."""
        if not self.terrain:
            return {
                "geo_land_fraction": 0.0,
                "geo_mean_roughness": 0.0,
            }
        water = self.terrain["water"]
        roughness = self.terrain["roughness"]
        return {
            "geo_land_fraction": float(np.mean(~water)),
            "geo_mean_roughness": float(np.mean(roughness)),
        }

    def state_dict(self):
        """Save terrain arrays."""
        return {
            "terrain": {k: v.copy() for k, v in self.terrain.items()}
        }

    def load_state_dict(self, d):
        """Restore terrain arrays."""
        if "terrain" in d and isinstance(d["terrain"], dict):
            self.terrain = {k: np.array(v, copy=True) for k, v in d["terrain"].items()}
        else:
            self.terrain = {k: np.array(v, copy=True) for k, v in d.items()}
        self._precompute()
