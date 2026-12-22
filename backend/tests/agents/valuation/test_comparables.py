
import pytest

from app.agents.valuation.comparables import ComparableAnalysis
from app.agents.valuation.models import ComparableCompany


def make_peer(
    name="Test Company",
    pe_ratio=None,
    ev_revenue=None,
    ev_ebitda=None,
):
    return ComparableCompany(
        name=name,
        ticker="TEST",
        market_cap=1_000_000.0,
        revenue=500_000.0,
        earnings=100_000.0,
        pe_ratio=pe_ratio,
        ev_revenue=ev_revenue,
        ev_ebitda=ev_ebitda,
    )


def test_average_multiple_calculates_mean():
    analysis = ComparableAnalysis([
        make_peer("Company A", pe_ratio=10.0),
        make_peer("Company B", pe_ratio=20.0),
        make_peer("Company C", pe_ratio=30.0),
    ])

    assert analysis.average_multiple("pe_ratio") == pytest.approx(20.0)


def test_average_multiple_includes_zero():
    analysis = ComparableAnalysis([
        make_peer("Company A", pe_ratio=0.0),
        make_peer("Company B", pe_ratio=20.0),
    ])

    assert analysis.average_multiple("pe_ratio") == pytest.approx(10.0)


def test_average_multiple_ignores_missing_values():
    analysis = ComparableAnalysis([
        make_peer("Company A", pe_ratio=10.0),
        make_peer("Company B", pe_ratio=None),
        make_peer("Company C", pe_ratio=20.0),
    ])

    assert analysis.average_multiple("pe_ratio") == pytest.approx(15.0)


def test_average_multiple_returns_zero_when_all_values_missing():
    analysis = ComparableAnalysis([
        make_peer("Company A"),
        make_peer("Company B"),
    ])

    assert analysis.average_multiple("pe_ratio") == 0.0


@pytest.mark.parametrize(
    "invalid_value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_average_multiple_rejects_non_finite_values(invalid_value):
    analysis = ComparableAnalysis([
        make_peer("Company A", pe_ratio=10.0),
        make_peer("Company B", pe_ratio=invalid_value),
    ])

    with pytest.raises(ValueError):
        analysis.average_multiple("pe_ratio")


def test_average_multiple_rejects_boolean_values():
    analysis = ComparableAnalysis([
        make_peer("Company A", pe_ratio=True),
    ])

    with pytest.raises(TypeError):
        analysis.average_multiple("pe_ratio")


def test_average_multiple_rejects_non_numeric_values():
    analysis = ComparableAnalysis([
        make_peer("Company A", pe_ratio="invalid"),
    ])

    with pytest.raises(TypeError):
        analysis.average_multiple("pe_ratio")


def test_average_multiple_rejects_empty_metric_name():
    analysis = ComparableAnalysis([
        make_peer("Company A", pe_ratio=10.0),
    ])

    with pytest.raises(ValueError):
        analysis.average_multiple("")


def test_average_multiple_rejects_non_string_metric():
    analysis = ComparableAnalysis([
        make_peer("Company A", pe_ratio=10.0),
    ])

    with pytest.raises(ValueError):
        analysis.average_multiple(None)


def test_valuation_summary_preserves_output_contract():
    analysis = ComparableAnalysis([
        make_peer(
            "Company A",
            pe_ratio=10.0,
            ev_revenue=2.0,
            ev_ebitda=8.0,
        ),
        make_peer(
            "Company B",
            pe_ratio=20.0,
            ev_revenue=4.0,
            ev_ebitda=12.0,
        ),
    ])

    summary = analysis.valuation_summary()

    assert summary == {
        "average_pe": 15.0,
        "average_ev_revenue": 3.0,
        "average_ev_ebitda": 10.0,
        "peer_count": 2,
    }


def test_constructor_rejects_non_list_companies():
    with pytest.raises(TypeError):
        ComparableAnalysis(None)
