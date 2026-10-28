import numpy as np
import pytest
import taichi as ti
from gpu import layout, k_ecology
from gpu.verify_support import world, atoms


@pytest.mark.parametrize('seed', [1, 2, 3, 991])
def test_full_waste_diffusion_against_cpu(seed):
    layout.init('cpu')
    cfg, chem, eco, st, _ = world(seed=seed)
    # 20 distinct incoming source slots force the gather/eviction path.
    eco.waste_cid[:] = (np.arange(st.n_cells * 4).reshape(-1, 4) % chem.n_compounds)
    eco.waste_qty[:] = np.linspace(.125, 9, st.n_cells * 4).reshape(-1, 4)
    st.upload_cells(eco)
    engine = k_ecology.build(st, cfg, chem=chem)
    before = atoms(st, chem, eco.bio_cids)
    for _ in range(20):
        eco._diffuse()
        engine.diffuse()
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before, rtol=2e-5, atol=2e-5)
    np.testing.assert_allclose(st.cells['stock'].to_numpy(), eco.stock, rtol=2e-5, atol=2e-5)
    np.testing.assert_array_equal(st.cells['waste_cid'].to_numpy(), eco.waste_cid)
    np.testing.assert_allclose(st.cells['waste_qty'].to_numpy(), eco.waste_qty, rtol=2e-5, atol=2e-5)


def test_host_queue_and_compound_bounds():
    layout.init('cpu')
    cfg, chem, eco, st, _ = world(n=1, width=1, height=1)
    engine = k_ecology.build(st, cfg, chem=chem)
    assert engine.waste_to_host(0).size == 0
    for limit in (-1, 1.5):
        with pytest.raises(ValueError):
            engine.waste_to_host(limit)
    for threshold in (-1, np.nan, np.inf):
        with pytest.raises(ValueError):
            engine.waste_to_host(1, threshold)
    with pytest.raises(ValueError):
        engine.emit(0, engine.max_compounds, 1)


@pytest.mark.parametrize('initial', [0.0, .125, 100.0])
def test_many_biomass_harvesters_share_a_finite_reservoir(initial):
    layout.init('cpu')
    cfg, chem, eco, st, _ = world(n=4097, width=1, height=1)
    engine = k_ecology.build(st, cfg, chem=chem)
    st.cells['bio'][0, 0] = initial
    received = ti.field(ti.f32, shape=(4097,))
    harvest = engine.harvest_bio_func

    @ti.kernel
    def compete():
        for i in range(4097):
            received[i] = harvest(0, 0, .375)
    compete()
    output = received.to_numpy()
    assert (output >= 0).all() and (output <= .375).all()
    remaining = float(st.cells['bio'][0, 0])
    assert remaining >= 0
    assert output.sum(dtype=np.float64) + remaining == pytest.approx(initial, abs=1e-5)
