from pathlib import Path
import math
import sys

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamlit_stats import km_point, simulate


def app(page):
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30).run()
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception
    return at


@pytest.mark.parametrize("page", ["Clinical overview", "Survival explorer", "Prognostic factors", "Model diagnostics", "Statistical reliability lab", "Methods & limitations"])
def test_pages(page):
    app(page)


def test_km_known_answer_and_boundaries():
    p = km_point([1, 2, 3], [1, 0, 1], 2)
    assert p["survival"] == pytest.approx(2/3)
    assert p["risk"] == 2
    assert p["loglog_lower"] < p["survival"] < p["loglog_upper"]
    assert not km_point([1,2], [1,0], 3)["supported"]
    assert math.isnan(km_point([1], [1], 1)["normal_lower"])
    p = km_point([1,2], [0,0], 1)
    assert p["normal_lower"] == p["normal_upper"] == 1
    assert math.isnan(p["loglog_lower"])
    assert km_point([1,1,2], [1,0,1], 1)["survival"] == pytest.approx(2/3)


def test_export_matches_r_horizons_and_group_counts():
    curves = pd.read_csv(ROOT / "artifacts/streamlit_survival_curves.csv")
    reference = pd.read_csv(ROOT / "artifacts/overall_survival.csv")
    overall = curves[curves.variable == "all"].set_index("time")
    for _, row in reference.iterrows():
        for key in ["survival", "risk", "normal_lower", "normal_upper", "loglog_lower", "loglog_upper"]:
            assert overall.loc[row.time, key] == pytest.approx(row[key])
    for variable in ["hormon", "meno", "grade"]:
        assert curves[(curves.variable == variable) & (curves.time == 0)].risk.sum() == 686


def test_group_selection_and_unsupported_followup():
    at = app("Survival explorer")
    at.selectbox[0].set_value("Hormonal therapy").run()
    at.select_slider[0].set_value(2659).run()
    assert not at.exception
    rows = at.dataframe[0].value
    no_therapy = rows[rows.Group == "No hormonal therapy"].iloc[0]
    assert not no_therapy.Supported
    assert pd.isna(no_therapy.Survival)
    at.selectbox[0].set_value("Tumor grade").run()
    assert not at.exception
    assert len(at.dataframe[0].value) == 3


def test_simulation_reproducibility_and_denominators():
    a = simulate(n=25, t0=30, replicates=50)
    pd.testing.assert_frame_equal(a, simulate(n=25, t0=30, replicates=50))
    assert (a.defined + a.undefined).eq(50).all()
    assert a.unsupported.gt(0).all()
    assert a.success_all.le(a.coverage_defined.fillna(1)).all()
    with pytest.raises(ValueError):
        simulate(n=10000)
    p = simulate(n=25, t0=0, replicates=50)
    assert p.loc[p.method == "loglog", "undefined"].iloc[0] == 50


def test_simulation_button():
    at = app("Statistical reliability lab")
    at.number_input[0].set_value(25)
    at.number_input[4].set_value(50)
    at.button[0].click().run()
    assert not at.exception
    assert "simulation_result" in at.session_state
    assert len(at.session_state["simulation_result"]) == 2
