import numpy as np
import pytest
from gpu import layout, metrics_k
from gpu.tables import PropertyTables
from gpu.verify_support import world


@pytest.mark.parametrize('alive', [0, 1, 65])
def test_population_edges_histogram_and_large_age_sum(alive):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=65, alive=alive)
    a['energy'][:] = np.arange(65, dtype=np.float32)
    a['age_ticks'][:] = 2000000000
    st.upload_agents(a)
    snap = metrics_k.build(st).snapshot()
    assert snap['n_alive'] == alive and snap['hist'].sum() == alive
    assert snap['energy_sum'] == pytest.approx(float(a['energy'][:alive].sum()), rel=2e-5)
    assert snap['mean_age_alive'] == pytest.approx(2e9 if alive else 0, rel=2e-5)


def test_histogram_quantization_bound_is_visible():
    # Independent pairwise formula validates the specified midpoint estimator.
    counts = np.zeros(64)
    counts[[0, 63]] = [199999, 1]
    edges = np.linspace(0, 100, 65)
    mids = .5 * (edges[:-1] + edges[1:])
    expected = (np.abs(mids[:, None] - mids) * counts[:, None] * counts).sum()
    expected /= 2 * counts.sum() * (counts * mids).sum()
    assert metrics_k.gini_from_histogram(counts, edges) == pytest.approx(expected)
    # This documents an OPEN accuracy limitation: true one-owner Gini is .999995.
    assert expected < .001


def test_table_upload_failure_does_not_partially_write():
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=1)
    tables = PropertyTables(64, chem)
    fields = tables.allocate_fields()
    fields['mass'].fill(-7)
    incomplete = {key: value for key, value in fields.items() if key != 'tox'}
    with pytest.raises(ValueError):
        tables.upload(incomplete)
    assert (fields['mass'].to_numpy() == -7).all()
    for capacity in (0, -1, 1.5):
        with pytest.raises(ValueError):
            PropertyTables(capacity)
