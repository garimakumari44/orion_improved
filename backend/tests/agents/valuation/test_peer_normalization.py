
import pytest

from app.agents.valuation.agent import ValuationAgent
from app.agents.valuation.models import ComparableCompany


def valid_peer(**overrides):
    peer = {
        "name": "Example Corp",
        "ticker": "EXM",
        "market_cap": 1_000_000,
        "revenue": 500_000,
        "earnings": 100_000,
        "ev_revenue": 2.0,
        "ev_ebitda": 8.0,
        "pe_ratio": 10.0,
    }
    peer.update(overrides)
    return peer


def test_normalizes_valid_dictionary_peer():
    result = ValuationAgent._normalize_peers([
        valid_peer()
    ])

    assert len(result) == 1
    assert isinstance(result[0], ComparableCompany)
    assert result[0].name == "Example Corp"
    assert result[0].market_cap == 1_000_000.0


@pytest.mark.parametrize(
    "field",
    ["market_cap", "revenue", "earnings"],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "invalid",
    ],
)
def test_rejects_invalid_required_numeric_fields(field, invalid_value):
    result = ValuationAgent._normalize_peers([
        valid_peer(**{field: invalid_value})
    ])

    assert result == []


@pytest.mark.parametrize(
    "field",
    ["ev_revenue", "ev_ebitda", "pe_ratio"],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "invalid",
    ],
)
def test_invalid_optional_multiple_does_not_enter_analysis(
    field,
    invalid_value,
):
    result = ValuationAgent._normalize_peers([
        valid_peer(**{field: invalid_value})
    ])

    assert len(result) == 1
    assert getattr(result[0], field) is None


def test_preserves_negative_earnings():
    result = ValuationAgent._normalize_peers([
        valid_peer(earnings=-50_000)
    ])

    assert len(result) == 1
    assert result[0].earnings == -50_000.0


def test_preserves_zero_financial_values():
    result = ValuationAgent._normalize_peers([
        valid_peer(
            market_cap=0,
            revenue=0,
            earnings=0,
        )
    ])

    assert len(result) == 1
    assert result[0].market_cap == 0.0
    assert result[0].revenue == 0.0
    assert result[0].earnings == 0.0


def test_rejects_missing_required_fields():
    peer = valid_peer()
    del peer["revenue"]

    result = ValuationAgent._normalize_peers([peer])

    assert result == []


def test_rejects_blank_company_identity():
    result = ValuationAgent._normalize_peers([
        valid_peer(name="   ")
    ])

    assert result == []


@pytest.mark.parametrize(
    "invalid_value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "invalid",
    ],
)
def test_validates_existing_comparable_company_instances(invalid_value):
    peer = ComparableCompany(
        name="Example Corp",
        ticker="EXM",
        market_cap=1_000_000,
        revenue=500_000,
        earnings=100_000,
        pe_ratio=invalid_value,
    )

    result = ValuationAgent._normalize_peers([peer])

    assert result == []


def test_skips_invalid_peer_without_discarding_valid_peers():
    result = ValuationAgent._normalize_peers([
        valid_peer(name="Valid Corp"),
        valid_peer(name="Invalid Corp", market_cap=float("nan")),
        valid_peer(name="Another Valid Corp"),
    ])

    assert len(result) == 2
    assert [peer.name for peer in result] == [
        "Valid Corp",
        "Another Valid Corp",
    ]


def test_non_list_non_dict_input_returns_empty_list():
    assert ValuationAgent._normalize_peers(None) == []
    assert ValuationAgent._normalize_peers("invalid") == []
