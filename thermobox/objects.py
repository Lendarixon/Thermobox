"""Immutable views over chemistry objects; physical state remains in the SoA."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Obj:
    """A compound, reaction or reusable primitive in one structural interface.

    Inputs/outputs are (compound id, stoichiometric count) pairs. This is a
    description, not an execution shortcut; Chem.react validates all physics.
    """
    inputs: tuple
    outputs: tuple
    properties: tuple
    energy_cost: float
    reliability: float
    token: str
    cid: int | None = None
