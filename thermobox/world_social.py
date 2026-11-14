"""Thermobox social world layer.

Pure-numpy emergent social layer integrating biological sex determination,
social expression style, noisy perception, competence profiles, prestige,
and mate choice as an optional World Layer.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Sequence
import numpy as np

from .layers import Layer
from .contracts import (
    WorldConfig,
    G_PERCEPT,
    G_LEARN,
    G_TIMEPREF,
    G_RISK,
    G_TRUST,
    G_SOCIAL,
    G_FECUND,
    A_HARVEST,
    A_REACT,
    A_SEIZE,
    A_OFFER,
    A_ACCEPT,
)
from . import sexgen
from . import social
from . import genetics


class SocialLayer(Layer):
    """Emergent social layer for sex determination, competence, and mate choice."""

    name = "social"

    def __init__(self, sim: Any) -> None:
        super().__init__(sim)
        n = int(self.sim.a["alive"].shape[0])
        self.sex_chr = np.zeros((n, 2), dtype=np.uint8)
        self.expr = np.ones((n, sexgen.STYLE_DIM), dtype=np.float32)
        self.competence = social.init_competence(n)
        self.arrays = {
            "sex_chr": self.sex_chr,
            "expr": self.expr,
            "competence": self.competence,
        }
        self.state = self.arrays
        self._prev_energy = np.zeros(n, dtype=np.float32)
        self._recent_mate_pairs: list[tuple[int, int]] = []

    # --- lifecycle -------------------------------------------------
    def on_init(self) -> None:
        """Initialize random sex 50/50 and expression style around 1.0."""
        rng = getattr(self.sim, "rng", None)
        if rng is None:
            rng = np.random.default_rng()

        n = self.sex_chr.shape[0]

        # 50/50 Mendelian sex: female [0, 0], male [0, 1]
        is_m = rng.random(n) < 0.5
        self.sex_chr[:, 0] = 0
        self.sex_chr[:, 1] = np.where(is_m, 1, 0).astype(np.uint8)

        # Expression around 1.0 clamped within valid bounds [0.5, 1.5]
        noise = rng.normal(0.0, 0.05, size=(n, sexgen.STYLE_DIM)).astype(np.float32)
        self.expr[:] = np.clip(1.0 + noise, sexgen.EXPR_MIN, sexgen.EXPR_MAX)

        self.competence[:] = 0.5
        self._prev_energy[:] = self.sim.a["energy"]

    def before_step(self) -> None:
        """Cache energy snapshot at start of tick for outcome delta tracking."""
        self._prev_energy[:] = self.sim.a["energy"]

    def after_step(self) -> None:
        """End of tick: update competence from outcomes and drift expression via social learning."""
        alive = self.sim.a["alive"]
        actions = self.sim.a["last_action"]
        delta_e = self.sim.a["energy"] - self._prev_energy

        # 1. Competence update from realized outcome proxies
        # Harvest: energy change
        harvest_mask = alive & (actions == A_HARVEST)
        harvest_idx = np.flatnonzero(harvest_mask)
        if len(harvest_idx) > 0:
            social.update_competence(
                self.competence,
                harvest_idx,
                social.CTX_HARVEST,
                delta_e[harvest_idx],
                0.0,
                rate=0.1,
            )

        # React: energy change
        react_mask = alive & (actions == A_REACT)
        react_idx = np.flatnonzero(react_mask)
        if len(react_idx) > 0:
            social.update_competence(
                self.competence,
                react_idx,
                social.CTX_REACT,
                delta_e[react_idx],
                0.0,
                rate=0.1,
            )

        # Seize: outcome proxy
        seize_mask = alive & (actions == A_SEIZE)
        seize_idx = np.flatnonzero(seize_mask)
        if len(seize_idx) > 0:
            social.update_competence(
                self.competence,
                seize_idx,
                social.CTX_SEIZE,
                delta_e[seize_idx],
                0.0,
                rate=0.1,
            )

        # Trade: event counts for the tick
        curr_tick = getattr(self.sim, "tick", 0)
        events = getattr(self.sim, "events", [])
        trade_counts: dict[int, int] = {}
        for ev in reversed(events):
            if ev.get("tick") != curr_tick:
                break
            ev_type = ev.get("type", "")
            if ev_type in ("trade", "market", "trade_fill", "offer_accept"):
                aid = ev.get("agent")
                if aid is not None:
                    trade_counts[aid] = trade_counts.get(aid, 0) + 1

        if trade_counts:
            for aid, count in trade_counts.items():
                rows = np.flatnonzero(alive & (self.sim.a["id"] == aid))
                if len(rows) > 0:
                    social.update_competence(
                        self.competence,
                        rows[0],
                        social.CTX_TRADE,
                        float(count),
                        0.0,
                        rate=0.1,
                    )

        # 2. Expression drifts by prestige-weighted imitation of highest-prestige co-located agent
        alive_idx = np.flatnonzero(alive)
        if len(alive_idx) > 1:
            c_mean = social.competence_scalar(self.competence[alive_idx])
            prest = social.prestige(
                energy=self.sim.a["energy"][alive_idx],
                trust_in=0.5,
                comp_mean=c_mean,
            )
            prestige_map = {row: float(prest[k]) for k, row in enumerate(alive_idx)}

            cells = defaultdict(list)
            for row in alive_idx:
                cell = (int(self.sim.a["x"][row]), int(self.sim.a["y"][row]))
                cells[cell].append(row)

            for cell, occupants in cells.items():
                if len(occupants) > 1:
                    best_teacher = max(occupants, key=lambda r: prestige_map[r])
                    p_teacher = prestige_map[best_teacher]
                    for learner in occupants:
                        if learner != best_teacher and p_teacher > prestige_map[learner]:
                            sexgen.learn_expression(
                                self.expr,
                                learner,
                                best_teacher,
                                prestige_weight=p_teacher,
                                lr=0.05,
                            )

    # --- trait stack (base x multipliers) --------------------------
    def trait_multiplier(self, name: str, idx: np.ndarray | Sequence[int]) -> np.ndarray:
        """Biological base by sex (sexgen.bio_base) x expression style for strength/risk/fecund."""
        idx_arr = np.asarray(idx, dtype=int)
        if len(idx_arr) == 0:
            return np.empty(0, dtype=np.float32)

        sexes = sexgen.determine_sex(self.sex_chr[idx_arr])
        trait_key = name.lower().strip()

        try:
            base_mult = sexgen.bio_base(sexes, trait_key)
        except (KeyError, ValueError):
            base_mult = np.ones(len(idx_arr), dtype=np.float32)

        if trait_key == "strength":
            # Aggression use (style index 1)
            style_mult = self.expr[idx_arr, 1]
            return (base_mult * style_mult).astype(np.float32)
        elif trait_key == "risk":
            # Risk taking (style index 0)
            style_mult = self.expr[idx_arr, 0]
            return (base_mult * style_mult).astype(np.float32)
        elif trait_key == "fecund":
            # Caretaking / investment (style index 2)
            style_mult = self.expr[idx_arr, 2]
            return (base_mult * style_mult).astype(np.float32)
        else:
            return np.asarray(base_mult, dtype=np.float32)

    # --- reproduction ----------------------------------------------
    def choose_mate(self, i: int, candidates: Sequence[int]) -> int:
        """Select opposite-sex candidate using noisy observation, mate score, and kin penalty."""
        if not candidates or not self.sim.a["alive"][i]:
            return -1

        chooser_sex = int(sexgen.determine_sex(self.sex_chr[i]))
        cand_list = [
            int(c)
            for c in candidates
            if 0 <= c < len(self.sim.a["alive"]) and self.sim.a["alive"][c] and c != i
        ]
        if not cand_list:
            return -1

        # Only opposite-sex candidates are eligible
        cand_sexes = np.array([int(sexgen.determine_sex(self.sex_chr[c])) for c in cand_list])
        eligible = [cand_list[idx] for idx in range(len(cand_list)) if cand_sexes[idx] != chooser_sex]
        if not eligible:
            return -1

        # Chooser pays a small courtship energy cost
        base_metab = float(getattr(self.sim.cfg, "base_metab", 1.0))
        courtship_cost = 1.0 * base_metab
        if float(self.sim.a["energy"][i]) < courtship_cost:
            return -1

        if hasattr(self.sim, "_pay"):
            self.sim._pay(i, courtship_cost)
        else:
            self.sim.a["energy"][i] = max(0.0, float(self.sim.a["energy"][i]) - courtship_cost)
            if hasattr(self.sim, "energy_heat"):
                self.sim.energy_heat += courtship_cost

        # Candidate sex norm for information cost
        alive = self.sim.a["alive"]
        all_sexes = sexgen.determine_sex(self.sex_chr)
        opp_sex = 1 - chooser_sex
        opp_mask = alive & (all_sexes == opp_sex)
        norm_opp = sexgen.norm_of_sex(self.expr, opp_mask)

        # Chooser vigilance / percept
        genome_i = self.sim.a["genome"][i]
        try:
            vig = float(genetics.vigilance(genome_i))
        except Exception:
            vig = float(genome_i[G_PERCEPT]) / 255.0

        rng = getattr(self.sim, "rng", None)

        # Preferences from existing genes + novelty preference from a gene byte
        g_risk = float(genome_i[G_RISK]) / 255.0
        g_trust = float(genome_i[G_TRUST]) / 255.0
        g_social = float(genome_i[G_SOCIAL]) / 255.0
        g_novelty = float(genome_i[G_TIMEPREF]) / 255.0

        chooser_pref = {
            "health": 1.0,
            "wealth": g_trust,
            "competence": g_social,
            "prestige": g_social,
            "similarity": 1.0 - g_risk,
            "novelty": g_novelty,
        }

        n_cands = len(eligible)
        obs_matrix = np.zeros((n_cands, 6), dtype=np.float32)
        dev_bonuses = np.zeros(n_cands, dtype=np.float32)
        kinships = np.zeros(n_cands, dtype=np.float32)

        xi, yi = int(self.sim.a["x"][i]), int(self.sim.a["y"][i])

        for k, c in enumerate(eligible):
            dev_c = sexgen.deviation(self.expr[c], norm_opp)
            info_mult = float(sexgen.information_cost_multiplier(dev_c))
            dist = float(abs(int(self.sim.a["x"][c]) - xi) + abs(int(self.sim.a["y"][c]) - yi))

            c_comp = float(social.competence_scalar(self.competence[c]))
            c_prest = float(social.prestige(
                energy=self.sim.a["energy"][c],
                trust_in=0.5,
                comp_mean=c_comp,
            ))
            sim_val = 1.0 - float(np.mean(np.abs(genome_i.astype(float) - self.sim.a["genome"][c].astype(float)))) / 255.0

            obs_matrix[k, 0] = social.perceive(float(self.sim.a["health"][c]), vig, dist, rng=rng, base_noise=0.1 * info_mult)
            obs_matrix[k, 1] = social.perceive(float(self.sim.a["energy"][c]), vig, dist, rng=rng, base_noise=1.0 * info_mult)
            obs_matrix[k, 2] = social.perceive(c_comp, vig, dist, rng=rng, base_noise=0.1 * info_mult)
            obs_matrix[k, 3] = social.perceive(c_prest, vig, dist, rng=rng, base_noise=0.1 * info_mult)
            obs_matrix[k, 4] = social.perceive(sim_val, vig, dist, rng=rng, base_noise=0.1 * info_mult)
            obs_matrix[k, 5] = social.perceive(float(dev_c), vig, dist, rng=rng, base_noise=0.1 * info_mult)

            dev_bonuses[k] = sexgen.attractiveness_bonus(dev_c, g_novelty)
            kinships[k] = social.relatedness(
                self.sim.a,
                int(self.sim.a["id"][i]),
                int(self.sim.a["id"][c]),
                depth=3,
            )

        scores = social.mate_score(
            chooser_pref,
            obs_matrix,
            kinship=kinships,
            expression_deviation_bonus=dev_bonuses,
        )

        budget = max(0.0, float(self.sim.a["energy"][i]))
        chosen_idx = social.choose_mate(
            scores,
            kinships,
            courtship_cost_budget=budget + courtship_cost,
            rng=rng,
            k=3.0,
            courtship_cost=courtship_cost,
        )

        if chosen_idx < 0 or chosen_idx >= len(eligible):
            return -1

        chosen_row = eligible[chosen_idx]
        self._recent_mate_pairs.append((i, chosen_row))
        if len(self._recent_mate_pairs) > 500:
            del self._recent_mate_pairs[:-500]
        return chosen_row

    def on_birth(self, child: int, mother: int, father: int) -> None:
        """Inherit sex, noisy expression style, reset competence, and apply mother endowment asymmetry."""
        rng = getattr(self.sim, "rng", None)
        if rng is None:
            rng = np.random.default_rng()

        # Sex chromosome inheritance
        if father >= 0:
            self.sex_chr[child] = sexgen.inherit_sex(
                self.sex_chr[mother],
                self.sex_chr[father],
                rng=rng,
            )
        else:
            self.sex_chr[child] = self.sex_chr[mother].copy()

        # Expression inheritance with mutation noise
        if father >= 0:
            parent_expr = 0.5 * (self.expr[mother] + self.expr[father])
        else:
            parent_expr = self.expr[mother].copy()

        noise = rng.normal(0.0, 0.05, size=sexgen.STYLE_DIM).astype(np.float32)
        self.expr[child] = np.clip(parent_expr + noise, sexgen.EXPR_MIN, sexgen.EXPR_MAX)

        # Competence reset
        self.competence[child, :] = 0.5

        # Maternal biological endowment asymmetry:
        # Extra cost (x1.5 total on investment, so 0.5 extra) transferred from mother to child ONLY.
        # In body mode, reproduce_body_sexual already splits mass & energy by anisogamy shares.
        if father >= 0 and "body" not in self.sim.a:
            m_sex = int(sexgen.determine_sex(self.sex_chr[mother]))
            f_sex = int(sexgen.determine_sex(self.sex_chr[father]))
            female_parent = mother if m_sex == sexgen.SEX_FEMALE else (
                father if f_sex == sexgen.SEX_FEMALE else mother
            )
            child_energy = float(self.sim.a["energy"][child])
            extra_cost = 0.5 * child_energy
            avail = float(self.sim.a["energy"][female_parent])
            transfer = max(0.0, min(avail, extra_cost))
            if transfer > 0:
                self.sim.a["energy"][female_parent] -= np.float32(transfer)
                self.sim.a["energy"][child] += np.float32(transfer)
                self.sim.a["wealth_peak"][child] = max(
                    self.sim.a["wealth_peak"][child],
                    self.sim.a["energy"][child],
                )

    # --- metrics / persistence ------------------------------------
    def metrics(self) -> dict[str, float]:
        """Summary social metrics."""
        alive = self.sim.a["alive"]
        alive_idx = np.flatnonzero(alive)
        if len(alive_idx) == 0:
            return {
                "soc_sex_ratio": 1.0,
                "soc_mate_assortment": 0.0,
                "soc_expression_divergence": 0.0,
                "soc_deviator_share": 0.0,
                "soc_competence_mean": 0.5,
            }

        s_ratio = float(sexgen.sex_ratio(self.sex_chr, alive))
        comp_mean = float(np.mean(self.competence[alive_idx]))

        sexes = sexgen.determine_sex(self.sex_chr)
        females = alive & (sexes == sexgen.SEX_FEMALE)
        males = alive & (sexes == sexgen.SEX_MALE)

        if np.any(females) and np.any(males):
            norm_f = sexgen.norm_of_sex(self.expr, females)
            norm_m = sexgen.norm_of_sex(self.expr, males)
            expr_div = float(np.linalg.norm(norm_m - norm_f) / np.sqrt(sexgen.STYLE_DIM))
        else:
            norm_f = np.ones(sexgen.STYLE_DIM, dtype=np.float32)
            norm_m = np.ones(sexgen.STYLE_DIM, dtype=np.float32)
            expr_div = 0.0

        devs = []
        if np.any(females):
            devs.append(sexgen.deviation(self.expr[females], norm_f))
        if np.any(males):
            devs.append(sexgen.deviation(self.expr[males], norm_m))

        if devs:
            all_devs = np.concatenate([np.atleast_1d(d) for d in devs])
            dev_share = float(np.mean(all_devs > 0.15))
        else:
            dev_share = 0.0

        if self._recent_mate_pairs:
            sims = []
            for i1, i2 in self._recent_mate_pairs[-50:]:
                if i1 < len(self.expr) and i2 < len(self.expr):
                    d = float(sexgen.deviation(self.expr[i1], self.expr[i2]))
                    sims.append(max(0.0, 1.0 - d))
            mate_assort = float(np.mean(sims)) if sims else 0.0
        else:
            mate_assort = 0.0

        return {
            "soc_sex_ratio": s_ratio,
            "soc_mate_assortment": mate_assort,
            "soc_expression_divergence": expr_div,
            "soc_deviator_share": dev_share,
            "soc_competence_mean": comp_mean,
        }

    def state_dict(self) -> dict[str, np.ndarray]:
        """Serialize state arrays."""
        return {
            "sex_chr": self.sex_chr.copy(),
            "expr": self.expr.copy(),
            "competence": self.competence.copy(),
        }

    def load_state_dict(self, d: dict[str, Any]) -> None:
        """Deserialize state arrays."""
        if "sex_chr" in d:
            self.sex_chr[:] = d["sex_chr"]
        if "expr" in d:
            self.expr[:] = d["expr"]
        if "competence" in d:
            self.competence[:] = d["competence"]
