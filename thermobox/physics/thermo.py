"""Thermodynamics and temperature field mechanics for Thermobox.

All equations use reduced units where K_B = 1.0.
"""
from __future__ import annotations

from numbers import Integral
import numpy as np

# Reduced Boltzmann constant (energy / temperature)
K_B: float = 1.0

# Reduced Stefan-Boltzmann radiative emission constant
SIGMA: float = 1.0


def entropy_change(n_particles_before, n_particles_after, n_atoms):
    """Configurational entropy change for a reaction or graph rewrite.

    More independent particles -> higher translational/configurational entropy.
    dS = K_B * (n_after - n_before) * ln(1 + n_atoms).
    Pure and vectorised.
    """
    is_scalar = (
        np.ndim(n_particles_before) == 0
        and np.ndim(n_particles_after) == 0
        and np.ndim(n_atoms) == 0
    )
    nb = np.asarray(n_particles_before, dtype=np.float64)
    na = np.asarray(n_particles_after, dtype=np.float64)
    natoms = np.asarray(n_atoms, dtype=np.float64)

    scale = np.log1p(np.maximum(natoms, 0.0))
    dS = K_B * (na - nb) * scale

    if is_scalar:
        return float(dS)
    return dS.astype(np.float32)


def gibbs(dH, dS, T):
    """Gibbs free energy change: dG = dH - T * dS.

    Pure and vectorised.
    """
    is_scalar = np.ndim(dH) == 0 and np.ndim(dS) == 0 and np.ndim(T) == 0
    dH_arr = np.asarray(dH, dtype=np.float64)
    dS_arr = np.asarray(dS, dtype=np.float64)
    T_arr = np.asarray(T, dtype=np.float64)

    dG = dH_arr - T_arr * dS_arr

    if is_scalar:
        return float(dG)
    return dG.astype(np.float32)


def arrhenius(Ea, T, A: float = 1.0):
    """Arrhenius reaction rate: k = A * exp(-Ea / (K_B * T)).

    Clipped exponent to prevent numerical underflow/overflow.
    Returns 0.0 when T <= 0.
    Pure and vectorised.
    """
    is_scalar = np.ndim(Ea) == 0 and np.ndim(T) == 0 and np.ndim(A) == 0
    Ea_arr = np.asarray(Ea, dtype=np.float64)
    T_arr = np.asarray(T, dtype=np.float64)
    A_val = np.asarray(A, dtype=np.float64)

    valid_T = T_arr > 1e-12
    safe_T = np.where(valid_T, T_arr, 1.0)

    exponent = np.clip(-Ea_arr / (K_B * safe_T), -80.0, 80.0)
    rate = np.where(valid_T, A_val * np.exp(exponent), 0.0)

    if is_scalar:
        return float(rate)
    return rate.astype(np.float32)


def q10(Ea, T):
    """Q10 temperature coefficient: ratio of rates at T + 10 vs T.

    q10 = exp((10 * Ea) / (K_B * T * (T + 10))).
    Always > 1 for Ea > 0 and T > 0.
    Pure and vectorised.
    """
    is_scalar = np.ndim(Ea) == 0 and np.ndim(T) == 0
    Ea_arr = np.asarray(Ea, dtype=np.float64)
    T_arr = np.maximum(np.asarray(T, dtype=np.float64), 1e-12)

    exponent = np.clip((10.0 * Ea_arr) / (K_B * T_arr * (T_arr + 10.0)), -80.0, 80.0)
    val = np.exp(exponent)

    if is_scalar:
        return float(val)
    return val.astype(np.float32)


def equilibrium_constant(dG, T):
    """Thermodynamic equilibrium constant: K = exp(-dG / (K_B * T)).

    Monotone decreasing in dG.
    Pure and vectorised.
    """
    is_scalar = np.ndim(dG) == 0 and np.ndim(T) == 0
    dG_arr = np.asarray(dG, dtype=np.float64)
    T_safe = np.maximum(np.asarray(T, dtype=np.float64), 1e-12)

    exponent = np.clip(-dG_arr / (K_B * T_safe), -80.0, 80.0)
    K = np.exp(exponent)

    if is_scalar:
        return float(K)
    return K.astype(np.float32)


def body_heat_exchange(T_body, T_env, mass, dt, k, cp=1.0, env_heat_capacity=None):
    """Coupled thermal exchange between an agent body and its cell environment.

    Surface area scales as mass**(2/3) (square-cube law).
    Relaxation rate gamma = k * surface / mass = k * mass**(-1/3).
    Returns (new_T_body, heat_flow) where heat_flow is heat transferred
    from body to environment: heat_flow = mass * cp * (T_body - new_T_body).
    By default the environment is a fixed-temperature reservoir. Supply its
    finite heat capacity for a coupled update that cannot overdraw the cell;
    the caller then changes T_env by heat_flow / env_heat_capacity.
    Pure and vectorised.
    """
    is_scalar = all(np.ndim(x) == 0 for x in (T_body, T_env, mass, dt, k, cp))
    if env_heat_capacity is not None:
        is_scalar = is_scalar and np.ndim(env_heat_capacity) == 0
    Tb = np.asarray(T_body, dtype=np.float64)
    Te = np.asarray(T_env, dtype=np.float64)
    m = np.maximum(np.asarray(mass, dtype=np.float64), 0.0)
    cap = m * np.maximum(np.asarray(cp, dtype=np.float64), 0.0)
    dt_val = np.maximum(np.asarray(dt, dtype=np.float64), 0.0)
    k_val = np.maximum(np.asarray(k, dtype=np.float64), 0.0)

    surface = m ** (2.0 / 3.0)
    conductance = k_val * surface
    gamma = conductance / np.maximum(cap, 1e-30)
    target = Te
    if env_heat_capacity is not None:
        env_cap = np.asarray(env_heat_capacity, dtype=np.float64)
        if np.any(env_cap <= 0):
            raise ValueError("environment heat capacity must be positive")
        target = (Tb * cap + Te * env_cap) / (cap + env_cap)
        gamma = gamma + conductance / env_cap
    decay = np.exp(-gamma * dt_val)

    new_Tb = np.where(cap > 0, target + (Tb - target) * decay, Tb)
    heat_flow = cap * (Tb - new_Tb)

    if is_scalar:
        return float(new_Tb), float(heat_flow)
    return new_Tb.astype(np.float32), heat_flow.astype(np.float32)


class ThermalField:
    """2D temperature field with solar absorption, conduction, and radiative loss.

    Conserves total energy strictly (total heat sum(T * C) changes only by flux in/out).
    """

    def __init__(
        self,
        width: int,
        height: int,
        rng=None,
        sigma: float = SIGMA,
        k_cond: float = 0.1,
    ):
        self.width = int(width)
        self.height = int(height)
        if self.width < 1 or self.height < 1:
            raise ValueError(f"Invalid dimensions ({self.width}, {self.height})")

        if rng is None:
            self.rng = np.random.default_rng(0)
        elif isinstance(rng, Integral):
            self.rng = np.random.default_rng(int(rng))
        else:
            self.rng = rng

        self.sigma = float(sigma)
        self.k_cond = float(k_cond)

        # State arrays shape (height, width)
        self.T = np.ones((self.height, self.width), dtype=np.float64)
        self.albedo = np.zeros((self.height, self.width), dtype=np.float32)
        self.heat_capacity = np.ones((self.height, self.width), dtype=np.float32)

        # Reaction heat accumulated between steps
        self._pending_reaction_heat = 0.0

    def _to_rc(self, cell) -> tuple[int, int]:
        """Convert scalar or coordinate tuple to (row, col)."""
        if isinstance(cell, (tuple, list, np.ndarray)):
            r, c = int(cell[0]), int(cell[1])
        else:
            idx = int(cell)
            r, c = divmod(idx, self.width)
        if not (0 <= r < self.height and 0 <= c < self.width):
            raise IndexError(
                f"Cell {cell} (row={r}, col={c}) out of bounds for field size ({self.height}, {self.width})"
            )
        return r, c

    def T_at(self, cell) -> float:
        """Hook to inspect cell temperature."""
        r, c = self._to_rc(cell)
        return float(self.T[r, c])

    def add_heat(self, cell, q: float) -> None:
        """Add reaction heat q into the specified cell."""
        r, c = self._to_rc(cell)
        q_val = float(q)
        cap = float(self.heat_capacity[r, c])
        if not np.isfinite(q_val) or cap <= 0.0:
            raise ValueError("heat must be finite and heat capacity positive")
        if q_val < -float(self.T[r, c]) * cap:
            raise ValueError("cannot extract more heat than the cell contains")
        self.T = self.T.astype(np.float64, copy=False)
        self.T[r, c] += q_val / cap
        self._pending_reaction_heat += q_val

    def set_heat_capacity(self, mass_per_element: np.ndarray, cp: np.ndarray | float) -> np.ndarray:
        """Compute heat capacity from cell matter inventory: C = sum_E (mass[C, E] * cp[E])."""
        m = np.asarray(mass_per_element, dtype=np.float32)
        c = np.asarray(cp, dtype=np.float32)

        if m.ndim == 3 and m.shape[0] == self.height and m.shape[1] == self.width:
            cap = np.sum(m * c, axis=-1)
        elif m.ndim == 2:
            if m.shape == (self.height, self.width):
                cap = m * c
            elif m.shape[0] == self.height * self.width:
                cap = np.sum(m * c, axis=-1).reshape(self.height, self.width)
            else:
                raise ValueError(
                    f"Incompatible mass_per_element shape {m.shape} for field size ({self.height}, {self.width})"
                )
        elif m.ndim == 1 and m.size == self.height * self.width:
            cap = (m * c).reshape(self.height, self.width)
        else:
            raise ValueError(f"Incompatible mass_per_element shape {m.shape}")

        self.heat_capacity = np.maximum(cap, 1e-6).astype(np.float32)
        return self.heat_capacity

    def step(self, dt: float, solar_flux: float | np.ndarray, matter_heat_capacity=None) -> dict[str, float]:
        """Advance thermal field by time dt.

        - Solar flux absorbed by latitude (cos of latitude from row) x (1 - albedo).
        - Conduction to 4-neighbours (no wrap, strictly conserves total thermal energy).
        - Radiative loss: sigma * T**4 * dt.
        - Reaction heat accounting.
        Returns dict with heat_in, heat_out for energy accounting.
        """
        dt_val = float(dt)
        if dt_val <= 0.0:
            return {
                "heat_in": 0.0,
                "heat_out": 0.0,
                "solar_in": 0.0,
                "reaction_in": 0.0,
                "radiation_out": 0.0,
            }

        old_heat = self.T.astype(np.float64) * self.heat_capacity.astype(np.float64)
        if matter_heat_capacity is not None:
            if isinstance(matter_heat_capacity, tuple):
                self.set_heat_capacity(*matter_heat_capacity)
            elif isinstance(matter_heat_capacity, np.ndarray):
                if matter_heat_capacity.shape == (self.height, self.width):
                    self.heat_capacity = np.maximum(matter_heat_capacity, 1e-6).astype(np.float32)
                elif matter_heat_capacity.size == self.height * self.width:
                    self.heat_capacity = np.maximum(
                        matter_heat_capacity.reshape(self.height, self.width), 1e-6
                    ).astype(np.float32)
            elif isinstance(matter_heat_capacity, (int, float)):
                self.heat_capacity = np.full(
                    (self.height, self.width), max(float(matter_heat_capacity), 1e-6), dtype=np.float32
                )

        C = self.heat_capacity.astype(np.float64)
        # Capacity changes alone do not supply energy. Incoming matter's
        # sensible heat must be credited separately via add_heat.
        T_curr = old_heat / C

        # 1. Absorbed solar flux by latitude
        # Latitude centered in cell row from -pi/2 to +pi/2
        lat = (np.arange(self.height, dtype=np.float64) + 0.5) / self.height * np.pi - np.pi / 2.0
        cos_lat = np.cos(lat)[:, None]  # shape (height, 1)

        albedo = np.clip(self.albedo.astype(np.float64), 0.0, 1.0)
        s_flux = np.asarray(solar_flux, dtype=np.float64)
        if s_flux.ndim == 1 and s_flux.size == self.width * self.height:
            s_flux = s_flux.reshape(self.height, self.width)
        q_solar = np.maximum(s_flux * cos_lat * (1.0 - albedo) * dt_val, 0.0)
        solar_in = float(np.sum(q_solar))

        # 2. Reaction heat accumulated
        reaction_in = float(self._pending_reaction_heat)
        self._pending_reaction_heat = 0.0

        # Total heat in
        heat_in = solar_in + max(0.0, reaction_in)

        # 3. Radiative loss: sigma * T**4 * dt
        # Cell cannot radiate more thermal energy than it currently holds + incoming solar
        max_radiatable = np.maximum(T_curr * C + q_solar, 0.0)
        q_rad_target = np.maximum(self.sigma * (np.maximum(T_curr, 0.0) ** 4) * dt_val, 0.0)
        q_rad = np.minimum(q_rad_target, max_radiatable)
        radiation_out = float(np.sum(q_rad))

        heat_out = radiation_out + max(0.0, -reaction_in)

        # Split source/radiation and conduction. Conducting from the old hot
        # state after radiating it away can overdraw a cell and create heat
        # when its negative temperature is clipped.
        T_curr = (T_curr * C + q_solar - q_rad) / C

        # 4. Conduction to 4-neighbours (no wrap, energy strictly conserved)
        delta_Q_cond = np.zeros((self.height, self.width), dtype=np.float64)

        if self.width > 1 and self.k_cond > 0.0:
            T_diff_h = T_curr[:, :-1] - T_curr[:, 1:]
            C1 = C[:, :-1]
            C2 = C[:, 1:]
            C_eff_h = (C1 * C2) / (C1 + C2)
            raw_flux_h = self.k_cond * T_diff_h * dt_val
            max_flux_h = 0.25 * C_eff_h * np.abs(T_diff_h)
            dQ_h = np.sign(T_diff_h) * np.minimum(np.abs(raw_flux_h), max_flux_h)
            delta_Q_cond[:, :-1] -= dQ_h
            delta_Q_cond[:, 1:] += dQ_h

        if self.height > 1 and self.k_cond > 0.0:
            T_diff_v = T_curr[:-1, :] - T_curr[1:, :]
            C1_v = C[:-1, :]
            C2_v = C[1:, :]
            C_eff_v = (C1_v * C2_v) / (C1_v + C2_v)
            raw_flux_v = self.k_cond * T_diff_v * dt_val
            max_flux_v = 0.25 * C_eff_v * np.abs(T_diff_v)
            dQ_v = np.sign(T_diff_v) * np.minimum(np.abs(raw_flux_v), max_flux_v)
            delta_Q_cond[:-1, :] -= dQ_v
            delta_Q_cond[1:, :] += dQ_v

        # 5. Apply net heat change
        # Each edge removes at most 1/4 of the donor's temperature
        # difference, so even four simultaneous outgoing edges are safe.
        self.T = T_curr + delta_Q_cond / C

        return {
            "heat_in": float(heat_in),
            "heat_out": float(heat_out),
            "solar_in": float(solar_in),
            "reaction_in": float(reaction_in),
            "radiation_out": float(radiation_out),
        }
