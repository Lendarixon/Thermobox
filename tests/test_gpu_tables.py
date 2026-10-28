import numpy as np
import pytest
import taichi as ti
from gpu import layout
from gpu.tables import PropertyTables
from thermobox.chem import Chem
from thermobox.contracts import PROP_DIM, P_TOXICITY


def test_property_tables_rows_match_chem():
    chem = Chem(1, 10)
    pt = PropertyTables(50)
    added = pt.refresh(chem)
    assert added == chem.n_compounds
    assert pt.filled == chem.n_compounds

    d = pt.as_dict()
    assert set(d.keys()) == {"mass", "prop", "exergy", "tox"}
    for k in ("mass", "prop", "exergy", "tox"):
        assert isinstance(d[k], np.ndarray)
        assert d[k].dtype == np.float32

    for cid in range(chem.n_compounds):
        assert pt.mass[cid] == pytest.approx(chem.mass(cid), rel=1e-5)
        assert np.allclose(pt.prop[cid], chem.properties(cid), atol=1e-5)
        assert pt.exergy[cid] == pytest.approx(chem.exergy_value(cid), rel=1e-5)
        assert pt.tox[cid] == pytest.approx(chem.properties(cid)[P_TOXICITY], abs=1e-5)

    assert np.allclose(pt.tox[: chem.n_compounds], pt.prop[: chem.n_compounds, P_TOXICITY])


def test_property_tables_refresh_after_interning():
    chem = Chem(1, 10)
    pt = PropertyTables(50)
    pt.refresh(chem)
    assert pt.filled == 10

    # No new compounds -> refresh returns 0
    assert pt.refresh(chem) == 0
    assert pt.filled == 10

    # Intern one compound: diatomic
    new_cid1 = chem.intern((0, 1), ((0, 1, 1),))
    assert new_cid1 == 10
    added1 = pt.refresh(chem)
    assert added1 == 1
    assert pt.filled == 11
    assert pt.mass[new_cid1] == pytest.approx(chem.mass(new_cid1), rel=1e-5)
    assert np.allclose(pt.prop[new_cid1], chem.properties(new_cid1), atol=1e-5)
    assert pt.exergy[new_cid1] == pytest.approx(chem.exergy_value(new_cid1), rel=1e-5)
    assert pt.tox[new_cid1] == pytest.approx(chem.properties(new_cid1)[P_TOXICITY], abs=1e-5)

    # Intern a second compound: triatomic
    new_cid2 = chem.intern((0, 1, 2), ((0, 1, 1), (1, 2, 1)))
    assert new_cid2 == 11
    added2 = pt.refresh(chem)
    assert added2 == 1
    assert pt.filled == 12
    assert pt.mass[new_cid2] == pytest.approx(chem.mass(new_cid2), rel=1e-5)
    assert np.allclose(pt.prop[new_cid2], chem.properties(new_cid2), atol=1e-5)
    assert pt.exergy[new_cid2] == pytest.approx(chem.exergy_value(new_cid2), rel=1e-5)
    assert pt.tox[new_cid2] == pytest.approx(chem.properties(new_cid2)[P_TOXICITY], abs=1e-5)


def test_property_tables_value_error_before_write():
    chem = Chem(1, 10)
    pt = PropertyTables(8)  # max_compounds < 10

    with pytest.raises(ValueError, match="exceeds max_compounds"):
        pt.refresh(chem)

    # Verify nothing was written
    assert pt.filled == 0
    assert (pt.mass == 0.0).all()
    assert (pt.prop == 0.0).all()
    assert (pt.exergy == 0.0).all()
    assert (pt.tox == 0.0).all()

    # Boundary: exact capacity works, capacity + 1 raises without modifying filled
    pt10 = PropertyTables(10)
    assert pt10.refresh(chem) == 10
    assert pt10.filled == 10

    chem.intern((0, 1), ((0, 1, 1),))
    with pytest.raises(ValueError, match="exceeds max_compounds"):
        pt10.refresh(chem)
    assert pt10.filled == 10


def test_property_tables_upload_roundtrip_cpu():
    layout.init("cpu")
    chem = Chem(1, 10)
    chem.intern((0, 1), ((0, 1, 1),))
    pt = PropertyTables(20, chem=chem)
    assert pt.filled == 11

    ti_fields = {
        "mass": ti.field(ti.f32, shape=(20,)),
        "prop": ti.field(ti.f32, shape=(20, PROP_DIM)),
        "exergy": ti.field(ti.f32, shape=(20,)),
        "tox": ti.field(ti.f32, shape=(20,)),
    }

    pt.upload(ti_fields)

    assert np.allclose(ti_fields["mass"].to_numpy(), pt.mass)
    assert np.allclose(ti_fields["prop"].to_numpy(), pt.prop)
    assert np.allclose(ti_fields["exergy"].to_numpy(), pt.exergy)
    assert np.allclose(ti_fields["tox"].to_numpy(), pt.tox)

    # Test allocate_fields helper roundtrip
    ti_fields2 = pt.allocate_fields()
    pt.upload(ti_fields2)
    assert np.allclose(ti_fields2["mass"].to_numpy(), pt.mass)
    assert np.allclose(ti_fields2["prop"].to_numpy(), pt.prop)
    assert np.allclose(ti_fields2["exergy"].to_numpy(), pt.exergy)
    assert np.allclose(ti_fields2["tox"].to_numpy(), pt.tox)
