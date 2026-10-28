"""Conservative waste insertion for kernels with ONE thread per cell.

This function is deliberately not a general concurrent emitter. Callers must
bin agents and process each cell's occupants serially inside a cell thread.
Pass chem or atom_counts for every compound that can occur in inventories.
"""
import numpy as np
import taichi as ti
from thermobox.contracts import CELL_WASTE_SLOTS


def build(st, chem=None, atom_counts=None, max_compounds=64):
    E = st.n_elements
    size = max(E, max_compounds, chem.n_compounds if chem is not None else 0,
               len(atom_counts) if atom_counts is not None else 0)
    counts = np.zeros((size, E), np.float32)
    counts[:E] = np.eye(E, dtype=np.float32)
    if chem is not None:
        for cid in range(chem.n_compounds):
            counts[cid] = np.bincount(chem.graph(cid)[0], minlength=E)
    if atom_counts is not None:
        counts[:len(atom_counts)] = np.asarray(atom_counts, np.float32)
    atoms = ti.field(ti.f32, shape=counts.shape)
    atoms.from_numpy(counts)
    cids = st.cells['waste_cid']
    quantities = st.cells['waste_qty']
    stock = st.cells['stock']

    @ti.func
    def emit(cell, cid, qty):
        if 0 <= cell < st.n_cells and 0 <= cid < size and qty > 0.0:
            slot = -1
            free = -1
            for s in range(CELL_WASTE_SLOTS):
                if cids[cell, s] == cid:
                    slot = s
                if free < 0 and (cids[cell, s] < 0 or quantities[cell, s] <= 0.0):
                    free = s
            if slot < 0:
                slot = free
                if slot < 0:
                    slot = 0
                    for s in range(1, CELL_WASTE_SLOTS):
                        if ((cids[cell, s] < E and cids[cell, slot] >= E)
                                or ((cids[cell, s] < E) == (cids[cell, slot] < E)
                                    and quantities[cell, s] < quantities[cell, slot])):
                            slot = s
                    old = cids[cell, slot]
                    for e in range(E):
                        stock[cell, e] += atoms[old, e] * quantities[cell, slot]
                cids[cell, slot] = cid
                quantities[cell, slot] = 0.0
            quantities[cell, slot] += qty
    return emit
