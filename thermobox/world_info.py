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
- DECEPTION TRACKING & ATTRIBUTION: Distorted communications (lies) are logged into
  the DeceptionLedger owned by DiscoveryLayer (or a private fallback ledger if DiscoveryLayer
  is absent). Speaker gain is resolved by recording speaker energy at lie time and evaluating
  energy change N=50 ticks later in after_step(). Listener actions are marked when the listener
  later acts on stored K_PLACE, K_RECIPE, or K_PROP beliefs within a 50-tick horizon.
  Attribution limit: Exact downstream causal attribution in dense multi-agent simulations
  with concurrent foraging and trade is noisy; the resolve-by-window method provides a robust,
  bounded attribution estimate across the observation horizon.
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
    K_RECIPE,
    A_TELL,
    A_REACT,
    A_EXPLORE,
    A_CONSUME,
    A_HARVEST,
    G_SOCIAL,
    G_AGGR,
    G_TRUST,
    G_LEARN,
)
from .ledger import DeceptionLedger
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
    lie_scale: float = 1.0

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

        self.lie_scale = float(getattr(self.__class__, "lie_scale", 1.0))
        self.private_ledger: DeceptionLedger = DeceptionLedger(capacity=5000)
        self._lie_speaker_energy: dict[tuple[int, int], float] = {}
        self._pending_listener_lies: list[dict[str, Any]] = []

        if self.sim is not None:
            disc = self._get_discovery_layer()
            if disc is None and not hasattr(self.sim, "deception_log"):
                self.sim.deception_log = self.deception_log

    def on_init(self) -> None:
        """Called once at sim initialization or after loading."""
        disc = self._get_discovery_layer()
        if disc is None and self.sim is not None and not hasattr(self.sim, "deception_log"):
            self.sim.deception_log = self.deception_log

    def _get_discovery_layer(self):
        """Find the DiscoveryLayer instance via sim.layers if present."""
        if self.sim is not None:
            for layer in getattr(self.sim, "layers", []):
                if layer.__class__.__name__ == "DiscoveryLayer":
                    return layer
        return None

    @property
    def ledger(self) -> DeceptionLedger:
        """Return DiscoveryLayer ledger if available, else private fallback ledger."""
        disc = self._get_discovery_layer()
        if disc is not None and hasattr(disc, "ledger"):
            return disc.ledger
        return self.private_ledger

    def deception_log(self) -> np.ndarray:
        """Return structured numpy array copy of chronological deception records."""
        return self.ledger.to_array()

    def compute_lie_prob(self, speaker_idx: int) -> float:
        """Compute the probability that speaker_idx distorts their payload."""
        a = self.sim.a
        aggr = float(a["genome"][speaker_idx, G_AGGR]) / 255.0
        trust_gene = float(a["genome"][speaker_idx, G_TRUST]) / 255.0
        scale = float(getattr(self, "lie_scale", 1.0))
        if scale > 1.0:
            return min(1.0, max(0.8, 0.2 * aggr * (1.0 - trust_gene) * scale))
        return min(1.0, max(0.0, 0.2 * aggr * (1.0 - trust_gene) * scale))

    def record_lie(
        self,
        tick: int | None = None,
        speaker: int = -1,
        listener: int = -1,
        kind: int = 0,
        subject: int = 0,
        true_value: float = 0.0,
        told_value: float = 0.0,
        stored: bool = False,
        acted: bool = False,
        listener_gain: float = 0.0,
        speaker_gain: float = 0.0,
        resolved: bool = False,
        **kwargs: Any,
    ) -> int:
        """Record deceptive statement into DiscoveryLayer or private ledger."""
        disc = self._get_discovery_layer()
        if disc is not None and hasattr(disc, "record_lie"):
            return disc.record_lie(
                tick=tick,
                speaker=speaker,
                listener=listener,
                kind=kind,
                subject=subject,
                true_value=true_value,
                told_value=told_value,
                stored=stored,
                acted=acted,
                listener_gain=listener_gain,
                speaker_gain=speaker_gain,
                resolved=resolved,
                **kwargs,
            )
        if tick is None:
            tick = getattr(self.sim, "tick", 0) if self.sim is not None else 0
        return self.private_ledger.record(
            tick=int(tick),
            speaker=int(speaker),
            listener=int(listener),
            kind=int(kind),
            subject=int(subject),
            true_value=float(true_value),
            told_value=float(told_value),
            stored=bool(stored),
            acted=bool(acted),
            listener_gain=float(listener_gain),
            speaker_gain=float(speaker_gain),
            resolved=bool(resolved),
        )

    def mark_acted(
        self,
        speaker: int,
        listener: int,
        subject: int,
        tick: int | None = None,
        listener_gain: float = 0.0,
    ) -> bool:
        """Mark matching lie as acted upon in ledger."""
        disc = self._get_discovery_layer()
        if disc is not None:
            if hasattr(disc, "mark_acted"):
                return disc.mark_acted(
                    speaker=speaker,
                    listener=listener,
                    subject=subject,
                    tick=tick,
                    listener_gain=listener_gain,
                )
            elif hasattr(disc, "ledger"):
                return disc.ledger.mark_acted(
                    speaker=speaker,
                    listener=listener,
                    subject=subject,
                    tick=tick,
                    listener_gain=listener_gain,
                )
        return self.private_ledger.mark_acted(
            speaker=speaker,
            listener=listener,
            subject=subject,
            tick=tick,
            listener_gain=listener_gain,
        )

    def resolve_ledger(
        self,
        window: int | tuple[int, int] | None,
        speaker_gain_fn_or_arrays: Any,
    ) -> int:
        """Resolve statements within window in active ledger."""
        disc = self._get_discovery_layer()
        if disc is not None:
            if hasattr(disc, "resolve"):
                return disc.resolve(window, speaker_gain_fn_or_arrays)
            elif hasattr(disc, "ledger"):
                return disc.ledger.resolve(window, speaker_gain_fn_or_arrays)
        return self.private_ledger.resolve(window, speaker_gain_fn_or_arrays)

    def resolve_remaining(self) -> int:
        """Resolve all remaining unresolved statements with current speaker energy delta."""
        if self.sim is None:
            return 0

        def speaker_gain_fn(rec):
            sp_id = int(rec["speaker"])
            rec_tick = int(rec["tick"])
            init_e = self._lie_speaker_energy.get((sp_id, rec_tick))
            sp_candidates = np.flatnonzero(self.sim.a["id"] == sp_id)
            if len(sp_candidates) and self.sim.a["alive"][sp_candidates[0]]:
                cur_e = float(self.sim.a["energy"][sp_candidates[0]])
            else:
                cur_e = 0.0
            if init_e is not None:
                return cur_e - init_e
            return cur_e

        return self.resolve_ledger(window=None, speaker_gain_fn_or_arrays=speaker_gain_fn)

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

                # Lie distortion: aggr, trust gene, and configurable lie_scale
                lie_prob = self.compute_lie_prob(i)
                payload_val = val.copy()
                is_lie = (rng.random() < lie_prob)
                if is_lie:
                    if kind == K_PROP:
                        factor = 0.5 if rng.random() < 0.5 else 1.5
                        true_val = float(val[1])
                        told_val = float(val[1] * factor)
                        if told_val == true_val:
                            told_val = true_val + 1.0
                        payload_val[1] = np.float32(told_val)
                    elif kind == K_DANGER:
                        true_val = float(val[0])
                        told_val = float(1.0 - min(1.0, max(0.0, val[0])))
                        if told_val == true_val:
                            told_val = 1.0 if true_val == 0.0 else 0.0
                        payload_val[0] = np.float32(told_val)
                    else:
                        true_val = float(val[0])
                        told_val = float(-val[0])
                        if told_val == true_val:
                            told_val = 1.0
                        payload_val[0] = np.float32(told_val)

                # Discount confidence by trust and hops
                subj_id = int(a["id"][i])
                found, trust_entry, _ = knowledge.mem_read(a, j, K_TRUST, subj_id, tick)
                if found:
                    trust = min(1.0, max(0.0, float(trust_entry[0])))
                else:
                    trust = float(a["genome"][j, G_TRUST]) / 255.0

                discounted_conf = conf * trust * (0.9 ** (hops + 1))
                written_slot = knowledge.mem_write(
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
                stored = bool(written_slot >= 0) if written_slot is not None else False

                if is_lie:
                    speaker_id = int(a["id"][i])
                    listener_id = int(a["id"][j])
                    self.record_lie(
                        tick=tick,
                        speaker=speaker_id,
                        listener=listener_id,
                        kind=kind,
                        subject=subj,
                        true_value=true_val,
                        told_value=told_val,
                        stored=stored,
                        acted=False,
                        listener_gain=0.0,
                        speaker_gain=0.0,
                        resolved=False,
                    )
                    self._lie_speaker_energy[(speaker_id, tick)] = float(a["energy"][i])
                    if stored:
                        self._pending_listener_lies.append({
                            "speaker": speaker_id,
                            "listener": listener_id,
                            "kind": kind,
                            "subject": subj,
                            "tick": tick,
                            "listener_initial_energy": float(a["energy"][j]),
                        })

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

    def after_step(self) -> None:
        """End-of-tick hook: detect belief actions and resolve window speaker gains."""
        if self.sim is None:
            return

        current_tick = int(getattr(self.sim, "tick", 0))
        a = self.sim.a
        width = int(self.sim.cfg.width)

        # 1. Check pending listener actions
        if self._pending_listener_lies:
            alive = a["alive"]
            ids = a["id"]
            remaining = []
            for item in self._pending_listener_lies:
                lie_tick = item["tick"]
                if current_tick - lie_tick > 50:
                    continue
                l_id = item["listener"]
                candidates = np.flatnonzero(ids == l_id)
                if not len(candidates) or not alive[candidates[0]]:
                    continue
                l_idx = int(candidates[0])
                l_cell = int(a["y"][l_idx]) * width + int(a["x"][l_idx])
                l_action = int(a["last_action"][l_idx])

                acted = False
                k = item["kind"]
                s = item["subject"]
                if k == K_PLACE and l_cell == s:
                    acted = True
                elif k == K_RECIPE and l_action in (A_REACT, A_EXPLORE):
                    acted = True
                elif k == K_PROP and l_action in (A_CONSUME, A_HARVEST):
                    acted = True

                if acted:
                    gain = float(a["energy"][l_idx]) - float(item["listener_initial_energy"])
                    self.mark_acted(
                        speaker=item["speaker"],
                        listener=l_id,
                        subject=s,
                        tick=lie_tick,
                        listener_gain=gain,
                    )
                else:
                    remaining.append(item)
            self._pending_listener_lies = remaining

        # 2. Resolve speaker gains for statements reached N=50 ticks later
        target_tick = current_tick - 50
        if target_tick >= 0:
            def speaker_gain_fn(rec):
                sp_id = int(rec["speaker"])
                rec_tick = int(rec["tick"])
                init_e = self._lie_speaker_energy.get((sp_id, rec_tick))
                sp_candidates = np.flatnonzero(self.sim.a["id"] == sp_id)
                if len(sp_candidates) and self.sim.a["alive"][sp_candidates[0]]:
                    cur_e = float(self.sim.a["energy"][sp_candidates[0]])
                else:
                    cur_e = 0.0
                if init_e is not None:
                    return cur_e - init_e
                return cur_e

            self.resolve_ledger(window=target_tick, speaker_gain_fn_or_arrays=speaker_gain_fn)

        # 3. Bound cache size
        if len(self._lie_speaker_energy) > 10000:
            old_cutoff = current_tick - 200
            self._lie_speaker_energy = {
                k: v for k, v in self._lie_speaker_energy.items() if k[1] >= old_cutoff
            }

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
        d = {
            "production": self.lexicons.production.copy(),
            "assoc": self.lexicons.assoc.copy(),
            "heat_spent": float(self.heat_spent),
            "cumulative_hits": int(self._cumulative_hits),
            "cumulative_attempts": int(self._cumulative_attempts),
        }
        if hasattr(self, "private_ledger"):
            d["private_ledger"] = self.private_ledger.to_dict()
        return d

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
        if "private_ledger" in d:
            self.private_ledger = DeceptionLedger.from_dict(d["private_ledger"])
