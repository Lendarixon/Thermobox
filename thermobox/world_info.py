"""InfoLayer: general information transfer layer for Thermobox.

Language is not a hardcoded feature, but one possible emergent form of
costly, noisy, private-lexicon information transfer between agents.

Simplification and design notes:
- SIMPLIFICATION: The payload (kind, subject, value, confidence) travels with
  the pattern only when decode(meaning) equals the encoded meaning bucket (success).
  When decode fails, the transmission is unsuccessful and the listener stores nothing,
  avoiding memory pollution from ungrounded signals.
- OUTCOME REWARDS: Tracking contradictory observations across future ticks is
  skipped in this layer to avoid invasive modifications to the core simulation's
  observation routines. Instead, reinforcement occurs ostensively during shared-attention
  interactions in the same cell and through prestige-weighted convention imitation.
"""
from __future__ import annotations

import math
from typing import Any
import numpy as np

from .layers import Layer
from .contracts import (
    MEM_SLOTS,
    K_EMPTY,
    K_PLACE,
    K_PROP,
    K_DANGER,
    K_TRUST,
    A_TELL,
    G_SOCIAL,
    G_AGGR,
    G_TRUST,
    G_LEARN,
)
from . import channels
from . import knowledge

try:
    from . import social
except ImportError:
    social = None


def stable_meaning(kind: int, subj: int, m: int = 8) -> int:
    """Stable 64-bit integer mixing to compute meaning bucket mod M."""
    h = (int(kind) * 0x9E3779B97F4A7C15 + int(subj) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    h ^= (h >> 30)
    h = (h * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    h ^= (h >> 27)
    return int(h % m)


class InfoLayer(Layer):
    """General information transfer layer using noisy channels and private lexicons."""

    name = "info"

    def __init__(
        self,
        sim,
        spec: channels.ChannelSpec | None = None,
        n_meanings: int = 8,
        symbols: int = 2,
        alphabet: int = 8,
    ) -> None:
        super().__init__(sim)
        if spec is None:
            self.spec = channels.ChannelSpec(
                medium="acoustic",
                range=1,
                bandwidth=symbols,
                alphabet=alphabet,
                noise=0.02,
                persistence=0.0,
                emit_cost=0.01,
                attend_cost=0.002,
            )
        else:
            self.spec = spec

        self.n_meanings = int(n_meanings)
        self.symbols = int(symbols)
        self.alphabet = int(self.spec.alphabet)

        # Allocate lexicons for all agent slots up to max_agents
        n_capacity = max(int(sim.cfg.max_agents), len(sim.a["alive"]))
        self.lexicons = channels.Lexicons(
            n_agents=n_capacity,
            n_meanings=self.n_meanings,
            alphabet=self.alphabet,
            symbols=self.symbols,
            rng=sim.rng,
        )

        self.heat_spent = 0.0
        self._cumulative_hits = 0
        self._cumulative_attempts = 0
        self._last_success_rate = 0.0
        self._last_agreement = 0.0
        self._last_distinct_patterns = 0.0
        self._last_mi = 0.0

    def mass_total(self) -> float:
        """Mass held by this layer (matter stored outside agents/eco). Conserved at 0."""
        return 0.0

    def exchange_phase(self) -> bool:
        """Execute noisy, costly communication phase between agents.

        Replaces the built-in exact exchange mechanism. Returns True so the sim skips
        the built-in exact exchange path.
        """
        a = self.sim.a
        alive_indices = np.flatnonzero(a["alive"])
        if len(alive_indices) < 2:
            return True

        tick = int(self.sim.tick)
        rng = self.sim.rng
        width = int(self.sim.cfg.width)
        height = int(self.sim.cfg.height)
        r = max(0, int(self.spec.range))

        # Spatial index: (x, y) -> list of agent indices
        grid: dict[tuple[int, int], list[int]] = {}
        for idx in alive_indices:
            coord = (int(a["x"][idx]), int(a["y"][idx]))
            grid.setdefault(coord, []).append(int(idx))

        tick_hits = 0
        tick_attempts = 0
        speaker_meanings: list[int] = []
        listener_meanings: list[int] = []

        # Iterate through alive agents to find speakers
        shuffled_speakers = alive_indices.copy()
        rng.shuffle(shuffled_speakers)

        for i in shuffled_speakers:
            if not a["alive"][i]:
                continue

            social_prob = float(a["genome"][i, G_SOCIAL]) / 255.0
            wants_to_speak = (a["last_action"][i] == A_TELL) or (rng.random() < social_prob * 0.45)
            if not wants_to_speak:
                continue

            xi, yi = int(a["x"][i]), int(a["y"][i])

            # Gather candidate listeners within spec.range
            cell_mates = [c for c in grid.get((xi, yi), ()) if c != i and a["alive"][c]]
            candidates: list[int] = []
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    nx = (xi + dx) % width
                    ny = (yi + dy) % height
                    for c_idx in grid.get((nx, ny), ()):
                        if c_idx != i and a["alive"][c_idx]:
                            candidates.append(c_idx)

            if not candidates:
                continue

            # Prioritize face-to-face shared attention in same cell when present
            if cell_mates and rng.random() < 0.8:
                j = int(rng.choice(cell_mates))
            else:
                j = int(rng.choice(candidates))

            xj, yj = int(a["x"][j]), int(a["y"][j])

            # Calculate distance (torus topology)
            dx = min(abs(xi - xj), width - abs(xi - xj))
            dy = min(abs(yi - yj), height - abs(yi - yj))
            dist = math.hypot(dx, dy)
            same_cell = (xi == xj and yi == yj)
            crowding = max(0, len(grid.get((xi, yi), [])) - 1)

            # Speaker selects one of its most confident/valuable slots
            best_slot = -1
            best_eff = -1.0
            for slot in range(MEM_SLOTS):
                k = int(a["m_kind"][i, slot])
                if k == K_EMPTY:
                    continue
                eff = float(a["m_conf"][i, slot]) * math.exp(
                    -knowledge.DEFAULT_DECAY * max(0, tick - int(a["m_stamp"][i, slot]))
                )
                if eff > best_eff:
                    best_eff = eff
                    best_slot = slot

            if best_slot >= 0:
                kind = int(a["m_kind"][i, best_slot])
                subj = int(a["m_subj"][i, best_slot])
                val = a["m_val"][i, best_slot].copy()
                conf = float(best_eff)
                hops = int(a["m_hops"][i, best_slot])
            else:
                # Fallback belief: knowledge of current cell
                kind = K_PLACE
                subj = int(yi * width + xi)
                val = np.array([float(a["last_action"][i]), float(a["energy"][i]), 0.0], dtype=np.float32)
                conf = 0.5
                hops = 0

            meaning = stable_meaning(kind, subj, self.n_meanings)

            # Encode pattern
            pattern = channels.encode(self.lexicons, speaker=i, meaning=meaning, rng=rng)
            emit_cost, attend_cost = channels.costs(pattern, self.spec)

            # Energy check: never negative energy; skip if too poor
            if a["energy"][i] < emit_cost or a["energy"][j] < attend_cost:
                continue

            # Deduct costs
            a["energy"][i] -= emit_cost
            a["energy"][j] -= attend_cost
            total_spent = emit_cost + attend_cost
            self.heat_spent += total_spent
            if hasattr(self.sim, "energy_heat"):
                self.sim.energy_heat += total_spent

            tick_attempts += 1
            self._cumulative_attempts += 1
            speaker_meanings.append(meaning)

            # Transmit with noise
            corrupted = channels.transmit(pattern, distance=dist, crowding=crowding, spec=self.spec, rng=rng)

            # Listener decodes
            decoded_m, decode_conf = channels.decode(self.lexicons, listener=j, pattern=corrupted)
            listener_meanings.append(decoded_m)

            # Prestige calculation
            e_i = float(a["energy"][i])
            e_j = float(a["energy"][j])
            rel_prestige = e_i / max(1.0, e_i + e_j)
            weight = 0.2 + 0.6 * rel_prestige
            if social is not None:
                try:
                    prestige_val = float(social.prestige(energy=e_i, trust_in=0.5))
                    weight = 0.2 + 0.6 * prestige_val
                except Exception:
                    pass
            weight = min(0.9, max(0.1, weight))

            # Shared attention ostensive learning when in same cell
            if same_cell:
                # Align both parties on the higher-prestige party's convention
                if e_i >= e_j:
                    t_idx, l_idx = i, j
                    ref_pat = pattern
                else:
                    t_idx, l_idx = j, i
                    ref_pat = channels.encode(self.lexicons, speaker=j, meaning=meaning, rng=rng)

                lr_l = 0.5 * (float(a["genome"][l_idx, G_LEARN]) / 255.0 + 0.2)
                lr_t = 0.25 * (float(a["genome"][t_idx, G_LEARN]) / 255.0 + 0.1)
                channels.learn_ostensive(self.lexicons, listener=l_idx, pattern=ref_pat, referent_meaning=meaning, lr=lr_l)
                channels.learn_ostensive(self.lexicons, listener=t_idx, pattern=ref_pat, referent_meaning=meaning, lr=lr_t)
                channels.imitate_convention(self.lexicons, learner=l_idx, teacher=t_idx, meaning=meaning, weight=max(0.7, weight))

                # Shared attention on current location referent
                cell_meaning = stable_meaning(K_PLACE, yi * width + xi, self.n_meanings)
                if cell_meaning != meaning:
                    cell_pat = channels.encode(self.lexicons, speaker=t_idx, meaning=cell_meaning, rng=rng)
                    channels.learn_ostensive(self.lexicons, listener=l_idx, pattern=cell_pat, referent_meaning=cell_meaning, lr=lr_l)
                    channels.learn_ostensive(self.lexicons, listener=t_idx, pattern=cell_pat, referent_meaning=cell_meaning, lr=lr_t)
                    channels.imitate_convention(self.lexicons, learner=l_idx, teacher=t_idx, meaning=cell_meaning, weight=0.7)

                # Cultural transmission of general vocabulary during face-to-face encounter
                extra_m = int(rng.integers(0, self.n_meanings))
                channels.imitate_convention(self.lexicons, learner=l_idx, teacher=t_idx, meaning=extra_m, weight=0.6)
            else:
                channels.imitate_convention(self.lexicons, learner=j, teacher=i, meaning=meaning, weight=weight)

            # Check communication success
            if decoded_m == meaning:
                tick_hits += 1
                self._cumulative_hits += 1

                # Lie distortion: aggr and trust gene
                aggr = float(a["genome"][i, G_AGGR]) / 255.0
                trust_gene = float(a["genome"][i, G_TRUST]) / 255.0
                lie_prob = 0.2 * aggr * (1.0 - trust_gene)
                payload_val = val.copy()
                if rng.random() < lie_prob:
                    if kind == K_PROP:
                        payload_val[1] *= 0.5 if rng.random() < 0.5 else 1.5
                    elif kind == K_DANGER:
                        payload_val[0] = 1.0 - min(1.0, max(0.0, payload_val[0]))
                    else:
                        payload_val[0] = -payload_val[0]

                # Discount confidence by trust and hops
                subj_id = int(a["id"][i])
                found, trust_entry, _ = knowledge.mem_read(a, j, K_TRUST, subj_id, tick)
                if found:
                    trust = min(1.0, max(0.0, float(trust_entry[0])))
                else:
                    trust = float(a["genome"][j, G_TRUST]) / 255.0

                discounted_conf = conf * trust * (0.9 ** (hops + 1))
                knowledge.mem_write(
                    a,
                    j,
                    kind,
                    subj,
                    payload_val,
                    discounted_conf,
                    tick,
                    src=int(a["id"][i]),
                    hops=hops + 1,
                )

                # Reinforce successful transmission for both parties
                lr_listener = 0.4 * (float(a["genome"][j, G_LEARN]) / 255.0 + 0.1)
                channels.learn_ostensive(
                    self.lexicons, listener=j, pattern=pattern, referent_meaning=meaning, lr=lr_listener
                )
                lr_speaker = 0.2 * (float(a["genome"][i, G_LEARN]) / 255.0 + 0.1)
                channels.learn_ostensive(
                    self.lexicons, listener=i, pattern=pattern, referent_meaning=meaning, lr=lr_speaker
                )
                channels.imitate_convention(self.lexicons, learner=j, teacher=i, meaning=meaning, weight=0.5)

        # Update metrics cache
        if self._cumulative_attempts > 0:
            self._last_success_rate = channels.success_rate(self._cumulative_hits, self._cumulative_attempts)
        else:
            self._last_success_rate = 0.0

        if speaker_meanings:
            self._last_mi = float(channels.mutual_information_estimate(speaker_meanings, listener_meanings))
        else:
            self._last_mi = 0.0

        # Association agreement within cells
        agreements: list[float] = []
        for cell_agents in grid.values():
            if len(cell_agents) >= 2:
                for k in range(min(5, len(cell_agents) - 1)):
                    u = cell_agents[k]
                    v = cell_agents[k + 1]
                    agreements.append(channels.association_agreement(self.lexicons, u, v))
                if len(agreements) >= 30:
                    break

        if not agreements and len(alive_indices) >= 2:
            # Fallback sample of alive pairs
            sample_size = min(20, len(alive_indices))
            sample = rng.choice(alive_indices, size=sample_size, replace=False)
            for k in range(sample_size - 1):
                agreements.append(channels.association_agreement(self.lexicons, int(sample[k]), int(sample[k + 1])))

        self._last_agreement = float(np.mean(agreements)) if agreements else 0.0

        # Distinct patterns per meaning
        sample_agents = alive_indices[:min(25, len(alive_indices))]
        dp_vals = [channels.distinct_patterns_per_meaning(self.lexicons, int(u)) for u in sample_agents]
        self._last_distinct_patterns = float(np.mean(dp_vals)) if dp_vals else 0.0

        return True

    def metrics(self) -> dict[str, float]:
        """Dictionary of information transfer metrics."""
        return {
            "info_success_rate": float(self._last_success_rate),
            "info_energy_spent": float(self.heat_spent),
            "info_assoc_agreement_within_cells": float(self._last_agreement),
            "info_distinct_patterns_per_meaning": float(self._last_distinct_patterns),
            "info_mutual_information_bits": float(self._last_mi),
        }

    def state_dict(self) -> dict[str, Any]:
        """Numpy arrays and counters saved with Sim.save."""
        return {
            "production": self.lexicons.production.copy(),
            "assoc": self.lexicons.assoc.copy(),
            "heat_spent": float(self.heat_spent),
            "cumulative_hits": int(self._cumulative_hits),
            "cumulative_attempts": int(self._cumulative_attempts),
        }

    def load_state_dict(self, d: dict[str, Any]) -> None:
        """Restore state from dictionary."""
        if "production" in d:
            self.lexicons.production = np.asarray(d["production"]).copy()
        if "assoc" in d:
            self.lexicons.assoc = np.asarray(d["assoc"]).copy()
        if "heat_spent" in d:
            self.heat_spent = float(d["heat_spent"])
        if "cumulative_hits" in d:
            self._cumulative_hits = int(d["cumulative_hits"])
        if "cumulative_attempts" in d:
            self._cumulative_attempts = int(d["cumulative_attempts"])
