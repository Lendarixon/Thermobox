"""Small shared fixtures and independent element accounting for verification."""
import numpy as np
from gpu import layout
from thermobox.chem import Chem
from thermobox.contracts import WorldConfig, alloc_agents
from thermobox.ecology import Ecology


def world(n=65, alive=None, seed=1, width=3, height=2):
    cfg = WorldConfig(seed=seed, width=width, height=height, n_elements=8,
                      n_agents=n, max_agents=n)
    chem = Chem(seed, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(seed))
    st = layout.GpuState(n, width, height, cfg.n_elements)
    a = alloc_agents(n)
    count = n if alive is None else alive
    a['alive'][:count] = True
    a['id'][:] = np.arange(n) + 1
    a['x'][:] = np.arange(n) % width
    a['y'][:] = (np.arange(n) // width) % height
    a['energy'][:count] = 96
    a['health'][:count] = 1
    a['genome'][:] = 128
    st.upload_agents(a)
    st.upload_cells(eco)
    st.seed[None] = seed
    return cfg, chem, eco, st, a


def atoms(st, chem, bio_cids):
    counts = np.asarray([np.bincount(chem.graph(cid)[0], minlength=st.n_elements)
                         for cid in range(chem.n_compounds)], np.float64)
    total = st.cells['stock'].to_numpy().sum(axis=0, dtype=np.float64)
    total += st.cells['bio'].to_numpy().sum(axis=0, dtype=np.float64) @ counts[bio_cids]
    for fields, cid_key, qty_key in ((st.agents, 'inv_cid', 'inv_qty'),
                                      (st.cells, 'waste_cid', 'waste_qty')):
        cids, qty = fields[cid_key].to_numpy(), fields[qty_key].to_numpy()
        valid = cids >= 0
        assert np.all(cids[valid] < len(counts)), 'unregistered compound'
        assert np.isfinite(qty).all() and (qty >= 0).all()
        total += (counts[cids[valid]] * qty[valid, None]).sum(axis=0)
    return total


def energy_heat(st):
    return (st.agents['energy'].to_numpy().sum(dtype=np.float64)
            + float(st.scalars[0]))
