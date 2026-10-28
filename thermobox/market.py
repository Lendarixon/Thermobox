"""Local barter using subjective beliefs and no common price or currency.

Utility is the derivative of base*s*log(1+quantity/s). Executions compare
changes in that integral, including the actual float32 inventory rounding.
Unbound quote methods need a chem argument; clear_cell binds chem/know/tick
for subsequent quotes. Quote noise is zero unless a Generator is supplied.
"""
from collections import namedtuple

from .contracts import *
from . import inventory as inv
from . import knowledge
from .opportunities import recipe_options


Trade = namedtuple("Trade", "tick cell a_id b_id a_cid a_qty b_cid b_qty")


@knowledge.njit(cache=True)
def _base_value_kernel(props, energy, saturation, elemental):
    clean = np.empty(PROP_DIM, dtype=np.float64)
    for p in range(PROP_DIM):
        value = float(props[p])
        clean[p] = value if np.isfinite(value) and value > 0 else 0.0
    energy_need = 1.0 + 10.0 / (1.0 + max(0.0, energy))
    benefit = (0.1 + clean[P_ENERGY_YIELD] * energy_need
               + clean[P_NUTRITION] + 0.3 * clean[P_HARDNESS]
               + 0.2 * clean[P_STABILITY] + 0.2 * clean[P_POWER]
               + 0.2 * clean[P_DEFENSE])
    base = benefit / (1.0 + clean[P_TOXICITY])
    return base / (1.0 + max(0.0, saturation)) if elemental else base


class Market:
    """Pairwise market. width is the world's width for cell=y*width+x logs."""

    def __init__(self, chem=None, know=None, rng=None, width=WorldConfig.width,
                 saturation_scale=4.0):
        if int(width) != width or width <= 0:
            raise ValueError("width must be a positive integer")
        if not np.isfinite(saturation_scale) or saturation_scale <= 0:
            raise ValueError("saturation_scale must be positive and finite")
        self.chem = chem
        self.know = knowledge if know is None else know
        self.rng = rng
        self.width = int(width)
        self.saturation_scale = float(saturation_scale)
        self.tick = 0

    def _base_value(self, a, i, cid, chem, know, tick, options=None):
        if chem is None:
            raise ValueError("a chemistry instance is required")
        # Truth is deliberately not queried: even the energy need uses beliefs.
        props = np.array(know.l2_predict(a, i, chem.features(cid)),
                         dtype=np.float64, copy=True)
        found, value, confidence = know.mem_read(a, i, K_PROP, cid, tick)
        if found and confidence > 0:
            prop = float(value[0])
            if np.isfinite(prop) and prop.is_integer() and 0 <= prop < PROP_DIM:
                props[int(prop)] = value[1]
        elemental = cid < chem.n_elements
        saturation = float(a['sat'][i, cid]) if elemental else 0.0
        direct = float(_base_value_kernel(props, float(a['energy'][i]), saturation, elemental))
        recipes = getattr(self, 'recipes', ())
        if options is None and recipes and np.any(a['m_kind'][i] == K_RECIPE):
            options, _, _ = recipe_options(a, i, chem, recipes, tick, inv.contents(a,i))
        if options:
            direct += options.get(cid, 0.)
        return direct

    def utility(self, a, i, cid, qty_have, chem=None):
        """Marginal value of one more unit, using remembered/L2 properties."""
        if not np.isfinite(qty_have) or qty_have < 0:
            raise ValueError("qty_have must be finite and nonnegative")
        base = self._base_value(a, i, cid, self.chem if chem is None else chem,
                                self.know, self.tick)
        return base / (1.0 + float(qty_have) / self.saturation_scale)

    def _quote(self, a, i, cid, selling, chem=None, rng=None):
        marginal = self.utility(a, i, cid, inv.total_qty(a, i, cid), chem)
        discount = 0.80 + 0.19 * float(a["genome"][i, G_TIMEPREF]) / 255.0
        risk = float(a["genome"][i, G_RISK]) / 255.0
        spread = 0.05 + 0.20 * (1.0 - risk)
        generator = self.rng if rng is None else rng
        noise = 0.0 if generator is None else float(generator.uniform(-0.02, 0.02))
        # Bounded noise is narrower than the minimum spread, so bid < ask
        # even when bid and ask draw independent perturbations.
        return (marginal / discount * (1.0 + spread + noise) if selling
                else marginal * discount * (1.0 - spread + noise))

    def bid(self, a, i, cid, chem=None, rng=None):
        return self._quote(a, i, cid, False, chem, rng)

    def ask(self, a, i, cid, chem=None, rng=None):
        return self._quote(a, i, cid, True, chem, rng)

    def _gain(self, before, after, bases):
        scale = self.saturation_scale
        return sum(base * scale * np.log1p(
            (after.get(cid, 0.0) - before.get(cid, 0.0))
            / (scale + before.get(cid, 0.0))) for cid, base in bases.items())

    def _swap(self, a, i, j, c1, q1, c2, q2, bases_i, bases_j):
        """Try atomically; restore all inventory fields on failed settlement."""
        fields = ("inv_cid", "inv_qty", "inv_age")
        saved = {key: a[key][[i, j]].copy() for key in fields}
        before_i, before_j = inv.contents(a, i), inv.contents(a, j)
        age_i = float(a["inv_age"][i, np.flatnonzero(a["inv_cid"][i] == c1)[0]])
        age_j = float(a["inv_age"][j, np.flatnonzero(a["inv_cid"][j] == c2)[0]])
        committed = False
        try:
            r1, r2 = inv.remove(a, i, c1, q1), inv.remove(a, j, c2, q2)
            if r1 != q1 or r2 != q2:
                return False
            if inv.add(a, i, c2, r2, age_j) != r2:
                return False
            if inv.add(a, j, c1, r1, age_i) != r1:
                return False
            after_i, after_j = inv.contents(a, i), inv.contents(a, j)
            for cid in (c1, c2):
                old = before_i.get(cid, 0) + before_j.get(cid, 0)
                new = after_i.get(cid, 0) + after_j.get(cid, 0)
                if not np.isclose(old, new, rtol=2e-7, atol=1e-9):
                    return False
            if (self._gain(before_i, after_i, bases_i) <= 1e-10
                    or self._gain(before_j, after_j, bases_j) <= 1e-10):
                return False
            committed = True
            return True
        finally:
            if not committed:
                for key in fields:
                    a[key][[i, j]] = saved[key]

    def _pair(self, a, i, j, tick, rng, chem, know):
        left, right = inv.contents(a, i), inv.contents(a, j)
        goods = sorted(set(left) | set(right))
        if not left or not right or len(goods) < 2:
            # No distinct barter pair can exist. Preserve the four quote heads'
            # random draws while skipping beliefs/recipe work with no outcome.
            generator = self.rng if rng is None else rng
            if isinstance(generator, np.random.Generator):
                generator.uniform(-0.02, 0.02, size=4 * len(goods))
            elif generator is not None:
                for _ in range(4 * len(goods)):
                    generator.uniform(-0.02, 0.02)
            rng.permutation(0)
            return None
        recipes = getattr(self, 'recipes', ())
        options_i = recipe_options(a,i,chem,recipes,tick,left)[0] if recipes else {}
        options_j = recipe_options(a,j,chem,recipes,tick,right)[0] if recipes else {}
        bases_i = {c: self._base_value(a, i, c, chem, know, tick, options_i) for c in goods}
        bases_j = {c: self._base_value(a, j, c, chem, know, tick, options_j) for c in goods}

        def quotes(index, cargo, bases, selling):
            discount = 0.80 + 0.19 * float(a['genome'][index, G_TIMEPREF]) / 255.0
            spread = 0.05 + 0.20 * (1.0 - float(a['genome'][index, G_RISK]) / 255.0)
            generator = self.rng if rng is None else rng
            result = {}
            for c in goods:
                marginal = bases[c] / (1.0 + cargo.get(c, 0.0) / self.saturation_scale)
                noise = 0.0 if generator is None else float(generator.uniform(-0.02, 0.02))
                result[c] = (marginal / discount * (1.0 + spread + noise) if selling
                             else marginal * discount * (1.0 - spread + noise))
            return result

        bids_i = quotes(i, left, bases_i, False)
        asks_i = quotes(i, left, bases_i, True)
        bids_j = quotes(j, right, bases_j, False)
        asks_j = quotes(j, right, bases_j, True)
        candidates = [(c1, c2) for c1 in sorted(left) for c2 in sorted(right)
                      if c1 != c2 and left[c1] > 0 and right[c2] > 0]
        for position in rng.permutation(len(candidates)):
            c1, c2 = candidates[int(position)]
            if bids_i[c2] <= 0 or asks_j[c2] <= 0:
                continue
            low = asks_i[c1] / bids_i[c2]
            high = bids_j[c1] / asks_j[c2]
            if not 0 < low < high:
                continue
            ratio = np.sqrt(low * high)  # q2 per q1: both reserve quotes agree.
            maximum = min(left[c1], right[c2] / ratio)
            # Full swaps can free slots in otherwise full inventories. Smaller
            # batches handle marginal gains that vanish over a large transfer.
            for fraction in (1.0, 0.5, 0.25, 0.125, 0.0625, 0.03125,
                             0.015625, 0.0078125, 0.00390625, 0.001953125):
                q1 = min(left[c1], float(np.float32(maximum * fraction)))
                q2 = min(right[c2], float(np.float32(q1 * ratio)))
                if min(q1, q2) <= 1e-8:
                    continue
                if self._swap(a, i, j, c1, q1, c2, q2, bases_i, bases_j):
                    cell = int(a["y"][i]) * self.width + int(a["x"][i])
                    trade = Trade(int(tick), cell, int(a["id"][i]), int(a["id"][j]),
                                  c1, q1, c2, q2)
                    self._remember(a, i, j, c1, c2, q2 / q1, tick, know)
                    self._remember(a, j, i, c2, c1, q1 / q2, tick, know)
                    return trade
        return None

    @staticmethod
    def _remember(a, i, j, given, received, ratio, tick, know):
        # K_PRICE subject=given cid, value=(received cid, received/given, 0).
        know.mem_write(a, i, K_PRICE, given, (received, ratio, 0), 1.0, tick)
        partner = int(a["id"][j])
        found, value, _ = know.mem_read(a, i, K_TRUST, partner, tick)
        trust = float(value[0]) if found else float(a["genome"][i, G_TRUST]) / 255
        know.mem_write(a, i, K_TRUST, partner,
                       (min(1.0, max(0.0, trust) + 0.05), 0, 0), 1.0, tick)

    def clear_cell(self, a, offerers, acceptors, tick, rng, chem, know):
        """Random matching without replacement, at most one swap per agent.

        Dead agents, self-pairs, duplicate indices and different positions do
        not trade. Mixed input cells are independently matched by position.
        """
        self.chem, self.know, self.tick = chem, know, int(tick)
        left = sorted({int(i) for i in offerers if a["alive"][i]})
        if not left:
            return []  # permutation(0) consumes no RNG state
        right = sorted({int(i) for i in acceptors if a["alive"][i]})
        if len(left) == len(right) == 1 and left[0] == right[0]:
            return []  # permutation(1) also consumes no RNG state
        used, trades = set(), []
        for pos in rng.permutation(len(left)):
            i = left[int(pos)]
            if i in used:
                continue
            candidates = [j for j in right if j != i and j not in used
                          and a["x"][i] == a["x"][j] and a["y"][i] == a["y"][j]]
            if not candidates:
                continue
            j = candidates[int(rng.integers(len(candidates)))]
            used.update((i, j))
            trade = self._pair(a, i, j, tick, rng, chem, know)
            if trade is not None:
                trades.append(trade)
        return trades

    @staticmethod
    def most_traded_share(trades_window):
        return most_traded_share(trades_window)

    @staticmethod
    def price_dispersion(trades, by_cell=True):
        return price_dispersion(trades, by_cell)


def most_traded_share(trades_window):
    """Volume proxy for a medium of exchange; no consumption is inferred.

    Count both sides' quantities. Empty windows return (-1, 0); ties use the
    smallest cid. Quantities are units of goods, rather than chemical mass.
    """
    volumes = {}
    for trade in trades_window:
        for cid, qty in ((trade.a_cid, trade.a_qty), (trade.b_cid, trade.b_qty)):
            if np.isfinite(qty) and qty > 0:
                volumes[cid] = volumes.get(cid, 0.0) + qty
    if not volumes:
        return -1, 0.0
    cid = min(volumes, key=lambda c: (-volumes[c], c))
    return int(cid), float(volumes[cid] / sum(volumes.values()))


def price_dispersion(trades, by_cell=True):
    """Mean coefficient of variation of barter ratios, separately by pair.

    Orient each pair as high-cid units per low-cid unit. By default compare
    volume-weighted cell prices; by_cell=False compares individual trades.
    One observation has zero dispersion. Different goods are never pooled.
    """
    groups = {}
    for index, trade in enumerate(trades):
        if (trade.a_cid == trade.b_cid or min(trade.a_qty, trade.b_qty) <= 0
                or not np.isfinite(trade.a_qty + trade.b_qty)):
            continue
        if trade.a_cid < trade.b_cid:
            pair, low, high = (trade.a_cid, trade.b_cid), trade.a_qty, trade.b_qty
        else:
            pair, low, high = (trade.b_cid, trade.a_cid), trade.b_qty, trade.a_qty
        cells = groups.setdefault(pair, {})
        bucket = trade.cell if by_cell else index
        totals = cells.setdefault(bucket, [0.0, 0.0])
        totals[0] += low
        totals[1] += high
    dispersions = []
    for cells in groups.values():
        prices = np.array([high / low for low, high in cells.values()])
        dispersions.append(float(prices.std() / prices.mean()))
    return float(np.mean(dispersions)) if dispersions else 0.0
