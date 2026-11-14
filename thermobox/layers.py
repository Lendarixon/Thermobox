"""World layers: the single plug-in protocol for optional mechanisms (owner requirement: everything
emerges from one consistent set of primitives; features are NOT special cases inside sim.py).

A Layer is switched on by a WorldConfig flag, owns its own state/arrays, and influences the sim ONLY
through the hooks below. The sim multiplies/combines hook results across layers. With no layers the sim
behaves exactly as before. Layers may read sim.a (agent arrays), sim.eco, sim.chem, sim.cfg, sim.tick,
sim.rng; they must conserve mass through sim.ledger(): report any matter they hold via mass_total().

All per-agent hooks take `idx` (int array of agent rows) and return arrays aligned with idx.
"""
from __future__ import annotations
import numpy as np


class Layer:
    name = "layer"

    def __init__(self, sim):
        self.sim = sim

    # --- lifecycle -------------------------------------------------
    def on_init(self):
        """Called once at the end of Sim.__init__ (and after load) - may reshape eco.cap, place agents..."""

    def before_step(self):
        """Start of every tick (before ecology.step)."""

    def after_step(self):
        """End of every tick (after deaths/births/metrics bookkeeping)."""

    # --- world / movement -----------------------------------------
    def passable(self, x, y):
        """bool or bool array: may an agent stand at cell (x,y) (scalars or int arrays)? Default all True."""
        xa = np.asarray(x)
        if xa.ndim == 0:
            return True
        return np.ones(len(xa), dtype=bool)

    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load):
        """float array >0: multiplier on the energy cost of moving idx from (x0,y0) to (x1,y1) carrying `load` mass."""
        return np.ones(len(idx), dtype=np.float32)

    # --- trait stack (base x multipliers) --------------------------
    def trait_multiplier(self, name, idx):
        """float array >0 multiplying the effective value of trait `name`
        (names: strength speed assim learn percept fecund metab risk ...)."""
        return np.ones(len(idx), dtype=np.float32)

    def lifespan_multiplier(self, idx):
        """float array >0 multiplying the reference lifespan (wear/environment factor)."""
        return np.ones(len(idx), dtype=np.float32)

    def harvest_multiplier(self, idx):
        return np.ones(len(idx), dtype=np.float32)

    def spoilage_multiplier(self, idx):
        return np.ones(len(idx), dtype=np.float32)

    # --- information exchange ---------------------------------------
    def exchange_phase(self):
        """Called once per tick where the sim would run its built-in exact slot exchange. Return True if this
        layer handled social information exchange this tick (the sim then skips the built-in exact path)."""
        return False

    # --- reproduction ----------------------------------------------
    def choose_mate(self, i, candidates):
        """Return a row from `candidates` (list of rows), -1 for 'accepts nobody', or None for 'no opinion'.
        The first layer with an opinion wins. Courtship energy costs are charged by the layer itself."""
        return None

    def on_birth(self, child, mother, father):
        """child row, parent rows (father may be -1 for solitary births)."""

    def on_death(self, idx):
        """rows that just died (before their slots are reused)."""

    # --- physics / biology hooks -----------------------------------
    def replace_metabolism(self) -> bool:
        """Return True to skip built-in metabolism energy drain (layer handles it in after_step)."""
        return False

    def replace_toxicity(self) -> bool:
        """Return True to skip built-in toxin health/energy loss."""
        return False

    def replace_reproduction(self) -> bool:
        """Return True to skip built-in births block (layer handles births in after_step)."""
        return False

    def replace_death_rules(self) -> bool:
        """Return True to skip built-in starve/toxin/age checks (layer decides deaths/ageing)."""
        return False

    def knowledge_inheritance_fraction(self) -> float | None:
        """Fraction of parent's knowledge slots inherited by child (None = built-in 0.3 in genetics.reproduce; layer may return 0.0)."""
        return None

    def heat_sink(self, cell_array, q_array):
        """Called with heat released per cell (e.g. from reactions)."""
        pass

    def action_candidates(self, i):
        """Extra energy-decider candidates for agent row i.

        Returns a list of (key, info): key is an opaque tuple the layer
        understands in execute_candidate; info is a dict with at least
        'kind' ('take'/'put'/'heat'), 'cid', 'qty', 'cost' (the TRUE energy
        cost the layer charges on execution, 0.0 when the move is free) and
        'cell'. Only physically possible moves are listed (matter present,
        room / cargo / energy to pay). The layer never scores: valuation is
        the energy decider's job (thermobox/decide_energy.py). Default []."""
        return []

    def cell_temperature(self, cells):
        """float array of temperatures for the given cells, or None if not modeled."""
        return None

    # --- accounting / persistence ----------------------------------
    def mass_total(self):
        """Mass held by this layer (matter it stores outside agents/eco), included in the ledger."""
        return 0.0

    def metrics(self):
        """dict of extra metric keys (prefix them) merged into the metrics summary."""
        return {}

    def state_dict(self):
        """dict of numpy arrays / picklable values saved with Sim.save."""
        return {}

    def load_state_dict(self, d):
        pass
