import numpy as np
from gpu import layout
from thermobox.contracts import alloc_agents, WorldConfig
from thermobox.ecology import Ecology
from thermobox.chem import Chem


def test_layout_roundtrip_cpu():
    layout.init("cpu")
    cfg = WorldConfig(seed=1, n_agents=50, width=8, height=8, max_agents=200)
    chem = Chem(1, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(1))
    st = layout.GpuState(64, 8, 8, cfg.n_elements)
    a = alloc_agents(64)
    a["energy"][:] = np.arange(64, dtype=np.float32)
    a["x"][:] = 3
    a["genome"][:] = 7
    st.upload_agents(a)
    st.upload_cells(eco)
    b = st.download_agents()
    assert np.allclose(b["energy"], a["energy"]) and (b["x"] == 3).all() and (b["genome"] == 7).all()
    c = st.download_cells()
    assert np.allclose(c["stock"], eco.stock)
