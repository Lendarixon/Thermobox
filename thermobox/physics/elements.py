"""Element table with periodic-like trends for physics-first Thermobox."""
from __future__ import annotations

from dataclasses import dataclass
from numbers import Integral
import numpy as np


@dataclass
class ElementTable:
    """Table of chemical elements with physical properties and periodic trends."""

    mass: np.ndarray        # float32[n]: atomic mass (monotonically increasing)
    radius: np.ndarray      # float32[n]: covalent radius (grows down period, shrinks across)
    eneg: np.ndarray        # float32[n]: electronegativity (rises with family, falls with period)
    valence: np.ndarray     # int8[n]: valence electrons (1..4)
    cp: np.ndarray          # float32[n]: specific heat per unit mass (falls with mass)
    bond_scale: np.ndarray  # float32[n]: characteristic bond energy scale
    symbols: tuple[str, ...]
    rarity: np.ndarray      # float32[n]: rarity in 0.05..1.0 (decreasing with mass)
    period: np.ndarray      # int32[n]: period index (row)
    family: np.ndarray      # int32[n]: family index (column)
    n: int

    def as_chem_arrays(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Return (elem_mass, elem_valence, elem_eneg, elem_rarity) in exact dtypes for Chem.

        elem_mass: float32[n]
        elem_valence: int8[n]
        elem_eneg: float32[n]
        elem_rarity: float32[n] (decreasing with mass, in 0.05..1.0)
        """
        return (
            self.mass.astype(np.float32, copy=False),
            self.valence.astype(np.int8, copy=False),
            self.eneg.astype(np.float32, copy=False),
            self.rarity.astype(np.float32, copy=False),
        )

    def __len__(self) -> int:
        return self.n

    def __getitem__(self, idx: int | slice):
        if isinstance(idx, slice):
            return {
                "mass": self.mass[idx],
                "radius": self.radius[idx],
                "eneg": self.eneg[idx],
                "valence": self.valence[idx],
                "cp": self.cp[idx],
                "bond_scale": self.bond_scale[idx],
                "rarity": self.rarity[idx],
                "symbols": self.symbols[idx],
            }
        i = int(idx)
        if not (0 <= i < self.n):
            raise IndexError(f"Element index {i} out of bounds for table of size {self.n}")
        return {
            "symbol": self.symbols[i],
            "mass": float(self.mass[i]),
            "radius": float(self.radius[i]),
            "eneg": float(self.eneg[i]),
            "valence": int(self.valence[i]),
            "cp": float(self.cp[i]),
            "bond_scale": float(self.bond_scale[i]),
            "rarity": float(self.rarity[i]),
            "period": int(self.period[i]),
            "family": int(self.family[i]),
        }

    def __repr__(self) -> str:
        return f"ElementTable(n={self.n}, mass=[{self.mass[0]:.2f}..{self.mass[-1]:.2f}])"


def generate_elements(n: int, seed: int = 0) -> ElementTable:
    """Generate n elements (8..32) with periodic-like physical trends.

    Periodic trends:
    - Elements are arranged into 4 families per period.
    - Within a period, valence rises 1..4 then repeats in subsequent periods.
    - Electronegativity rises with family index and falls with period index.
    - Radius grows with period index and shrinks across a period.
    - Mass grows monotonically with element index.
    - Specific heat cp falls with mass (Dulong-Petit proxy).
    - Bond scale grows with electronegativity and falls with radius.
    - Rarity decreases with mass, strictly in 0.05..1.0.
    - Deterministic per seed with small seeded jitter.
    """
    if not isinstance(n, Integral) or not (8 <= n <= 32):
        raise ValueError(f"n must be an integer between 8 and 32, got {n}")
    n = int(n)

    rng = np.random.default_rng(seed)

    # 4 families per period (0..3)
    p = (np.arange(n) // 4).astype(np.int32)
    f = (np.arange(n) % 4).astype(np.int32)

    # Valence: rises 1..4 within each period, then repeats
    valence = (f + 1).astype(np.int8)

    # Electronegativity: rises with family (+0.5/fam), falls with period (-0.1/per)
    jitter_eneg = rng.uniform(-0.02, 0.02, size=n).astype(np.float32)
    eneg = (1.6 + 0.5 * f - 0.1 * p).astype(np.float32) + jitter_eneg

    # Radius: grows with period (+0.15/per), shrinks across period (-0.08/fam)
    jitter_rad = rng.uniform(-0.01, 0.01, size=n).astype(np.float32)
    radius = (1.2 + 0.15 * p - 0.08 * f).astype(np.float32) + jitter_rad

    # Mass: grows monotonically with element index
    dm = 2.0 + rng.uniform(0.2, 1.0, size=n).astype(np.float32)
    mass = (4.0 + np.cumsum(dm)).astype(np.float32)

    # Specific heat: falls with mass (cp ~ 1 / sqrt(mass))
    cp = (8.0 / np.sqrt(mass)).astype(np.float32)

    # Bond scale: grows with electronegativity, falls with radius
    jitter_bs = rng.uniform(-0.01, 0.01, size=n).astype(np.float32)
    bond_scale = (1.5 * (eneg / radius)).astype(np.float32) + jitter_bs

    # Rarity: decreasing with mass, strictly in 0.05..1.0
    norm_m = ((mass - mass[0]) / (mass[-1] - mass[0])).astype(np.float64)
    rarity = np.clip(1.0 - 0.95 * norm_m, 0.05, 1.0).astype(np.float32)
    rarity[0] = np.float32(1.0)
    rarity[-1] = np.float32(0.05)

    # Name-less symbols: E0, E1, ..., E{n-1}
    symbols = tuple(f"E{i}" for i in range(n))

    return ElementTable(
        mass=mass,
        radius=radius,
        eneg=eneg,
        valence=valence,
        cp=cp,
        bond_scale=bond_scale,
        symbols=symbols,
        rarity=rarity,
        period=p,
        family=f,
        n=n,
    )
