"""Thermobox modifiers: base x multipliers stack and wear accumulator.

Provides:
- ModifierStack: registers trait modifier functions and computes effective trait values.
- default_stack: registers sensible default multipliers for organism traits.
- WearAccumulator: tracks accumulated wear / stress and computes lifespan multiplier.
- make_neutral_context: utility to build a neutral agent context.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable
import numpy as np

from thermobox.contracts import GENE_NAMES


def make_neutral_context(n: int = 1) -> dict[str, np.ndarray]:
    """Return a neutral context dict for n agents where all default multipliers evaluate to 1.0."""
    return {
        "health": np.ones(n, dtype=np.float32),
        "energy": np.ones(n, dtype=np.float32),
        "hunger": np.zeros(n, dtype=np.float32),
        "toxin_exposure": np.zeros(n, dtype=np.float32),
        "age_frac": np.zeros(n, dtype=np.float32),
        "skill": np.zeros(n, dtype=np.float32),
        "matter_effect": np.zeros(n, dtype=np.float32),
    }


class ModifierStack:
    """Stack of multiplicative trait modifiers with clipping [0.1, 10.0]."""

    def __init__(self) -> None:
        # Map trait_name -> list of (modifier_name, fn)
        self._modifiers: dict[str, list[tuple[str, Callable[[dict[str, Any]], np.ndarray]]]] = defaultdict(list)

    def add(
        self,
        name_or_trait: str,
        fn_or_name: Any = None,
        fn: Any = None,
        *,
        trait: str | None = None,
        name: str | None = None,
    ) -> None:
        """Register a modifier function.

        Supported calling patterns:
          add("strength", fn)
          add("strength", "hunger_mult", fn)
          add("hunger_mult", fn, trait="strength")
          add(name="hunger_mult", fn=fn, trait="strength")
          add(name="strength", fn=fn)
        """
        actual_trait: str | None = trait
        actual_name: str | None = name
        actual_fn: Callable[[dict[str, Any]], np.ndarray] | None = None

        if fn is not None:
            actual_trait = name_or_trait
            actual_name = str(fn_or_name)
            actual_fn = fn
        elif callable(fn_or_name):
            actual_fn = fn_or_name
            if actual_trait is None:
                actual_trait = name_or_trait
            if actual_name is None:
                actual_name = getattr(actual_fn, "__name__", name_or_trait)
        elif fn_or_name is None and callable(fn):
            actual_fn = fn
            if actual_trait is None:
                actual_trait = name_or_trait
            if actual_name is None:
                actual_name = getattr(actual_fn, "__name__", name_or_trait)
        else:
            raise ValueError("No callable modifier function provided to add().")

        if actual_trait is None:
            actual_trait = name_or_trait

        self._modifiers[actual_trait].append((actual_name, actual_fn))

    def effective(
        self,
        base_array: float | np.ndarray,
        trait_name: str,
        ctx: dict[str, Any],
    ) -> np.ndarray:
        """Compute effective trait values: base * prod(multipliers), clipped to [0.1, 10]."""
        base = np.asarray(base_array, dtype=np.float32)
        modifiers = self._modifiers.get(trait_name, [])

        if not modifiers:
            # Check if ctx contains array to preserve vectorization shape
            for v in ctx.values():
                if isinstance(v, np.ndarray) and v.ndim >= 1 and base.ndim == 0:
                    return np.full(v.shape, base, dtype=np.float32)
            return np.asarray(base * np.float32(1.0), dtype=np.float32)

        # Compute product of all multipliers registered for this trait
        prod_mult = np.ones_like(base, dtype=np.float32)
        for _, modifier_fn in modifiers:
            m = np.asarray(modifier_fn(ctx), dtype=np.float32)
            prod_mult = prod_mult * m

        # Product of multipliers clipped to [0.1, 10]
        prod_mult = np.clip(prod_mult, 0.1, 10.0)
        return np.asarray(base * prod_mult, dtype=np.float32)

    def multiplier(self, trait_name: str, ctx: dict[str, Any]) -> np.ndarray:
        """Compute the combined multiplier for trait_name alone, clipped to [0.1, 10]."""
        return self.effective(1.0, trait_name, ctx)


def default_stack() -> ModifierStack:
    """Create a ModifierStack pre-registered with standard biological multipliers."""
    stack = ModifierStack()

    def _health(ctx: dict[str, Any]) -> np.ndarray:
        return np.clip(np.asarray(ctx.get("health", 1.0), dtype=np.float32), 0.0, 1.0)

    def _hunger(ctx: dict[str, Any]) -> np.ndarray:
        return np.clip(np.asarray(ctx.get("hunger", 0.0), dtype=np.float32), 0.0, 1.0)

    def _toxin(ctx: dict[str, Any]) -> np.ndarray:
        return np.maximum(0.0, np.asarray(ctx.get("toxin_exposure", 0.0), dtype=np.float32))

    # 1. strength: health scales strength, hunger lowers strength
    stack.add("strength", "health_scale", lambda ctx: 0.7 + 0.3 * _health(ctx))
    stack.add("strength", "hunger_scale", lambda ctx: 1.0 - 0.2 * _hunger(ctx))

    # 2. speed: health scales speed, hunger lowers speed
    stack.add("speed", "health_scale", lambda ctx: 0.7 + 0.3 * _health(ctx))
    stack.add("speed", "hunger_scale", lambda ctx: 1.0 - 0.2 * _hunger(ctx))

    # 3. assim: toxin lowers assim, health scales assim
    stack.add("assim", "toxin_scale", lambda ctx: 1.0 / (1.0 + 0.1 * _toxin(ctx)))
    stack.add("assim", "health_scale", lambda ctx: 0.8 + 0.2 * _health(ctx))

    # 4. learn: hunger lowers learn, toxin lowers learn
    stack.add("learn", "hunger_scale", lambda ctx: 1.0 - 0.2 * _hunger(ctx))
    stack.add("learn", "toxin_scale", lambda ctx: 1.0 / (1.0 + 0.1 * _toxin(ctx)))

    # 5. percept: health scales percept, toxin lowers percept
    stack.add("percept", "health_scale", lambda ctx: 0.8 + 0.2 * _health(ctx))
    stack.add("percept", "toxin_scale", lambda ctx: 1.0 / (1.0 + 0.1 * _toxin(ctx)))

    # 6. fecund: health scales fecund, hunger lowers fecund, toxin lowers fecund
    stack.add("fecund", "health_scale", lambda ctx: 0.7 + 0.3 * _health(ctx))
    stack.add("fecund", "hunger_scale", lambda ctx: 1.0 - 0.2 * _hunger(ctx))
    stack.add("fecund", "toxin_scale", lambda ctx: 1.0 / (1.0 + 0.1 * _toxin(ctx)))

    # 7. metab: hunger lowers metab (metabolic suppression), health scales metab
    stack.add("metab", "hunger_scale", lambda ctx: 1.0 - 0.15 * _hunger(ctx))
    stack.add("metab", "health_scale", lambda ctx: 0.8 + 0.2 * _health(ctx))

    # 8. risk: hunger raises risk
    stack.add("risk", "hunger_scale", lambda ctx: 1.0 + 0.25 * _hunger(ctx))

    return stack


class WearAccumulator:
    """Accumulates wear from hunger, toxin, and stress, with recovery and lifespan scaling."""

    def __init__(self, n: int, k: float = 0.0006, recovery_rate: float = 0.08) -> None:
        self.n = int(n)
        self.k = float(k)
        self.recovery_rate = float(recovery_rate)
        self.wear = np.zeros(self.n, dtype=np.float32)

    def update(
        self,
        hunger: float | np.ndarray = 0.0,
        toxin: float | np.ndarray = 0.0,
        stress: float | np.ndarray = 0.0,
        dt: float | np.ndarray = 1.0,
    ) -> np.ndarray:
        """Update wear over dt: damage accumulates wear, good conditions recover wear."""
        h = np.asarray(hunger, dtype=np.float32)
        t = np.asarray(toxin, dtype=np.float32)
        s = np.asarray(stress, dtype=np.float32)
        d_t = np.asarray(dt, dtype=np.float32)

        damage = h + t + s
        recovery = self.recovery_rate * np.maximum(0.0, 1.0 - damage)
        delta = (damage - recovery) * d_t
        self.wear = np.asarray(self.wear + delta, dtype=np.float32)

        # Floor wear so 1 + k*wear stays strictly positive,
        # allowing recovery up to the 1.3 max lifespan multiplier ceiling
        safe_k = max(self.k, 1e-6)
        min_wear = np.float32((1.0 / 1.35 - 1.0) / safe_k)
        self.wear = np.maximum(self.wear, min_wear)
        return self.wear

    def lifespan_multiplier(self, k: float | None = None) -> np.ndarray:
        """Return 1/(1+k*wear) bounded to [0.6, 1.3]. Good conditions give up to 1.3."""
        scale_k = self.k if k is None else float(k)
        denom = np.maximum(1.0 + scale_k * self.wear, 1e-6)
        raw = 1.0 / denom
        return np.clip(raw, 0.6, 1.3).astype(np.float32)

    def reset(self, idx: int | slice | np.ndarray | None = None) -> None:
        """Reset wear to 0 for specified index, slice, mask, or all agents."""
        if idx is None:
            self.wear.fill(0.0)
        else:
            self.wear[idx] = 0.0
