"""Property tables for compounds (Taichi CPU/Vulkan mirror of Chem).

Holds mass, properties, exergy value, and toxicity padded to max_compounds.
"""
from __future__ import annotations
import numpy as np
import taichi as ti
from thermobox.contracts import PROP_DIM, P_TOXICITY


class PropertyTables:
    """Device property tables built from Chem and copied to Taichi fields."""

    def __init__(self, max_compounds: int, chem=None):
        if int(max_compounds) != max_compounds or max_compounds <= 0:
            raise ValueError("max_compounds must be a positive integer")
        self.max_compounds = int(max_compounds)
        self.filled = 0
        self.mass = np.zeros(self.max_compounds, dtype=np.float32)
        self.prop = np.zeros((self.max_compounds, PROP_DIM), dtype=np.float32)
        self.exergy = np.zeros(self.max_compounds, dtype=np.float32)
        self.tox = np.zeros(self.max_compounds, dtype=np.float32)
        if chem is not None:
            self.refresh(chem)

    @property
    def n_filled(self) -> int:
        return self.filled

    @property
    def n_compounds(self) -> int:
        return self.filled

    def refresh(self, chem) -> int:
        """Refresh table rows from chem for cids filled..chem.n_compounds-1.

        Raises ValueError BEFORE writing anything if chem.n_compounds > max_compounds.
        Returns the count of newly added rows.
        """
        target = int(chem.n_compounds)
        if target > self.max_compounds:
            raise ValueError(
                f"chem.n_compounds ({target}) exceeds max_compounds ({self.max_compounds})"
            )
        start = self.filled
        if target <= start:
            return 0
        for cid in range(start, target):
            m = float(chem.mass(cid))
            p = np.asarray(chem.properties(cid), dtype=np.float32)
            e = float(chem.exergy_value(cid))
            self.mass[cid] = m
            self.prop[cid] = p
            self.exergy[cid] = e
            self.tox[cid] = p[P_TOXICITY]
        self.filled = target
        return target - start

    def as_dict(self) -> dict[str, np.ndarray]:
        """Return numpy arrays dictionary."""
        return {
            "mass": self.mass,
            "prop": self.prop,
            "exergy": self.exergy,
            "tox": self.tox,
        }

    def allocate_fields(self) -> dict[str, ti.Field]:
        """Convenience factory creating matching Taichi fields."""
        return {
            "mass": ti.field(ti.f32, shape=(self.max_compounds,)),
            "prop": ti.field(ti.f32, shape=(self.max_compounds, PROP_DIM)),
            "exergy": ti.field(ti.f32, shape=(self.max_compounds,)),
            "tox": ti.field(ti.f32, shape=(self.max_compounds,)),
        }

    def upload(self, st_or_fields):
        """Copy numpy tables into Taichi fields (dict of fields or container)."""
        if isinstance(st_or_fields, dict):
            fields = st_or_fields
        elif hasattr(st_or_fields, "tables") and isinstance(st_or_fields.tables, dict):
            fields = st_or_fields.tables
        elif hasattr(st_or_fields, "fields") and isinstance(st_or_fields.fields, dict):
            fields = st_or_fields.fields
        else:
            fields = {
                k: getattr(st_or_fields, k)
                for k in ("mass", "prop", "exergy", "tox")
                if hasattr(st_or_fields, k)
            }

        # Validate the entire destination before mutating any device table.
        for name, source in self.as_dict().items():
            if name not in fields or tuple(fields[name].shape) != source.shape:
                raise ValueError(f"missing or incorrectly shaped field: {name}")
            if fields[name].dtype != ti.f32:
                raise ValueError(f"field {name} must use f32")
        for name, source in self.as_dict().items():
            fields[name].from_numpy(np.ascontiguousarray(source))
