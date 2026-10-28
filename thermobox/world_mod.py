"""World modifiers layer: connects biological modifiers and wear to the simulation.

Implements ModifiersLayer(Layer) which provides:
- trait_multiplier(name, idx): effective trait multiplier using default_stack()
- lifespan_multiplier(idx): lifespan multiplier based on accumulated wear
- after_step(): updates wear accumulator from hunger, toxin, and stress
- on_birth(), on_death(): resets wear for newborns and dead agents
- state_dict(), load_state_dict(): persistence for wear state
- metrics(): mod_mean_wear, mod_mean_lifespan_mult
"""
from __future__ import annotations

from typing import Any
import numpy as np

from .layers import Layer
from .modifiers import default_stack, WearAccumulator, ModifierStack
from .contracts import A_SEIZE, G_LONGEV, G_TOXRES


class ModifiersLayer(Layer):
    name = "modifiers"

    def __init__(
        self,
        sim: Any,
        stack: ModifierStack | None = None,
        wear_k: float = 0.0006,
        recovery_rate: float = 0.08,
    ) -> None:
        super().__init__(sim)
        self.stack: ModifierStack = stack if stack is not None else default_stack()
        self.wear: WearAccumulator = WearAccumulator(
            sim.cfg.max_agents,
            k=wear_k,
            recovery_rate=recovery_rate,
        )

    def _build_ctx(self, idx: np.ndarray) -> dict[str, np.ndarray]:
        idx_arr = np.asarray(idx, dtype=np.int64)
        if idx_arr.ndim == 0:
            idx_arr = idx_arr.reshape(1)

        n = len(idx_arr)
        if n == 0:
            return {
                "health": np.zeros(0, dtype=np.float32),
                "energy": np.zeros(0, dtype=np.float32),
                "hunger": np.zeros(0, dtype=np.float32),
                "toxin_exposure": np.zeros(0, dtype=np.float32),
                "age_frac": np.zeros(0, dtype=np.float32),
                "skill": np.zeros(0, dtype=np.float32),
                "matter_effect": np.zeros(0, dtype=np.float32),
            }

        health = np.clip(np.asarray(self.sim.a["health"][idx_arr], dtype=np.float32), 0.0, 1.0)

        target = 80.0 * float(self.sim.cfg.base_metab)
        if target <= 0.0:
            target = 1.0
        energy = np.asarray(self.sim.a["energy"][idx_arr], dtype=np.float32)
        hunger = np.clip((target - energy) / target, 0.0, 1.0).astype(np.float32)

        genome = self.sim.a["genome"][idx_arr].astype(np.float32) / 255.0
        longev = genome[:, G_LONGEV]
        lifespan = float(self.sim.cfg.ticks_per_day) * 50.0 * (0.6 + longev)
        age_ticks = np.asarray(self.sim.a["age_ticks"][idx_arr], dtype=np.float32)
        age_frac = np.where(lifespan > 0, age_ticks / np.maximum(lifespan, 1e-6), 0.0).astype(np.float32)

        xs = self.sim.a["x"][idx_arr]
        ys = self.sim.a["y"][idx_arr]
        cells = ys.astype(np.int64) * self.sim.cfg.width + xs.astype(np.int64)
        if hasattr(self.sim, "eco") and hasattr(self.sim.eco, "toxicity"):
            unique_cells, inv_map = np.unique(cells, return_inverse=True)
            tox_vals = np.array(
                [float(self.sim.eco.toxicity(int(c))) for c in unique_cells],
                dtype=np.float32,
            )
            toxres = genome[:, G_TOXRES]
            toxin_exposure = (tox_vals[inv_map] * (1.0 - toxres)).astype(np.float32)
        else:
            toxin_exposure = np.zeros(n, dtype=np.float32)

        if "skill" in self.sim.a:
            skill = np.asarray(self.sim.a["skill"][idx_arr], dtype=np.float32)
        elif "competence" in self.sim.a:
            skill = np.asarray(self.sim.a["competence"][idx_arr], dtype=np.float32)
        elif hasattr(self.sim, "competence") and callable(self.sim.competence):
            skill = np.asarray(self.sim.competence(idx_arr), dtype=np.float32)
        elif (
            hasattr(self.sim, "knowledge")
            and hasattr(self.sim.knowledge, "competence")
            and callable(self.sim.knowledge.competence)
        ):
            skill = np.asarray(self.sim.knowledge.competence(idx_arr), dtype=np.float32)
        else:
            skill = np.full(n, 0.5, dtype=np.float32)

        return {
            "health": health,
            "energy": energy,
            "hunger": hunger,
            "toxin_exposure": toxin_exposure,
            "age_frac": age_frac,
            "skill": skill,
            "matter_effect": np.zeros(n, dtype=np.float32),
        }

    def trait_multiplier(self, name: str, idx: Any) -> np.ndarray:
        """Effective trait multiplier for agents at idx."""
        idx_arr = np.asarray(idx, dtype=np.int64)
        if idx_arr.ndim == 0:
            idx_arr = idx_arr.reshape(1)
        if len(idx_arr) == 0:
            return np.ones(0, dtype=np.float32)

        ctx = self._build_ctx(idx_arr)
        base = np.ones(len(idx_arr), dtype=np.float32)
        mult = self.stack.effective(base, name, ctx)
        return np.asarray(mult, dtype=np.float32)

    def lifespan_multiplier(self, idx: Any) -> np.ndarray:
        """Lifespan multiplier for agents at idx from accumulated wear."""
        idx_arr = np.asarray(idx, dtype=np.int64)
        if idx_arr.ndim == 0:
            idx_arr = idx_arr.reshape(1)
        if len(idx_arr) == 0:
            return np.ones(0, dtype=np.float32)

        mults = self.wear.lifespan_multiplier()
        return mults[idx_arr].astype(np.float32)

    def after_step(self) -> None:
        """Update wear from hunger, toxin exposure, and stress at end of tick."""
        target = 80.0 * float(self.sim.cfg.base_metab)
        if target <= 0.0:
            target = 1.0

        alive = self.sim.a["alive"]
        energy = self.sim.a["energy"]
        n = len(alive)

        hunger = np.zeros(n, dtype=np.float32)
        hunger[alive] = np.clip((target - energy[alive]) / target, 0.0, 1.0)

        toxin = np.zeros(n, dtype=np.float32)
        alive_idx = np.flatnonzero(alive)
        if len(alive_idx) > 0 and hasattr(self.sim, "eco") and hasattr(self.sim.eco, "toxicity"):
            xs = self.sim.a["x"][alive_idx]
            ys = self.sim.a["y"][alive_idx]
            cells = ys.astype(np.int64) * self.sim.cfg.width + xs.astype(np.int64)
            unique_cells, inv_map = np.unique(cells, return_inverse=True)
            tox_vals = np.array(
                [float(self.sim.eco.toxicity(int(c))) for c in unique_cells],
                dtype=np.float32,
            )
            genome = self.sim.a["genome"][alive_idx].astype(np.float32) / 255.0
            toxres = genome[:, G_TOXRES]
            toxin[alive_idx] = (tox_vals[inv_map] * (1.0 - toxres)).astype(np.float32)

        stress = np.zeros(n, dtype=np.float32)
        attacked = self.sim.a["attacked_by"] >= 0
        seized = self.sim.a["last_action"] == A_SEIZE
        stress[alive] = (attacked[alive] | seized[alive]).astype(np.float32)

        self.wear.update(hunger=hunger, toxin=toxin, stress=stress, dt=1.0)
        self.wear.wear[~alive] = 0.0

    def on_birth(self, child: int, mother: int, father: int) -> None:
        """Reset wear for newborn agent row."""
        self.wear.reset(child)

    def on_death(self, idx: Any) -> None:
        """Reset wear for deceased agent rows."""
        self.wear.reset(idx)

    def state_dict(self) -> dict[str, Any]:
        """Serialize wear array for state checkpointing."""
        return {
            "wear": self.wear.wear.copy(),
        }

    def load_state_dict(self, d: dict[str, Any]) -> None:
        """Restore wear array from state dictionary."""
        if "wear" in d:
            arr = np.asarray(d["wear"], dtype=np.float32)
            if len(arr) == len(self.wear.wear):
                self.wear.wear[:] = arr
            else:
                n = min(len(self.wear.wear), len(arr))
                self.wear.wear[:n] = arr[:n]

    def metrics(self) -> dict[str, float]:
        """Summary metrics for modifiers layer."""
        alive = np.flatnonzero(self.sim.a["alive"])
        if len(alive) > 0:
            mean_wear = float(np.mean(self.wear.wear[alive]))
            mean_life = float(np.mean(self.wear.lifespan_multiplier()[alive]))
        else:
            mean_wear = 0.0
            mean_life = 1.0
        return {
            "mod_mean_wear": mean_wear,
            "mod_mean_lifespan_mult": mean_life,
        }
