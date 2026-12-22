
import math

import pytest

from app.agents.valuation.dcf import DCFModel


@pytest.fixture
def dcf_model():
    return DCFModel(
        growth_rate=0.05,
        discount_rate=0.10,
        terminal_growth=0.03,
    )


# =========================================================
# Valid DCF calculations
# =========================================================

def test_dcf_calculates_valid_valuation(dcf_model):
    result = dcf_model.calculate(
        free_cash_flow=100.0,
        shares_outstanding=10.0,
    )

    assert result.enterprise_value > 0
    assert result.equity_value > 0
    assert result.fair_value_per_share > 0

    assert math.isfinite(result.enterprise_value)
    assert math.isfinite(result.equity_value)
    assert math.isfinite(result.fair_value_per_share)


def test_dcf_projection_returns_expected_cashflows(dcf_model):
    cashflows = dcf_model.project_cashflows(
        initial_fcf=100.0,
        years=3,
    )

    assert cashflows == pytest.approx(
        [105.0, 110.25, 115.7625]
    )


# =========================================================
# Constructor validation
# =========================================================

@pytest.mark.parametrize(
    "field,value",
    [
        ("growth_rate", float("nan")),
        ("growth_rate", float("inf")),
        ("growth_rate", float("-inf")),
        ("discount_rate", float("nan")),
        ("discount_rate", float("inf")),
        ("terminal_growth", float("nan")),
        ("terminal_growth", float("-inf")),
    ],
)
def test_dcf_rejects_non_finite_assumptions(field, value):
    assumptions = {
        "growth_rate": 0.05,
        "discount_rate": 0.10,
        "terminal_growth": 0.03,
    }

    assumptions[field] = value

    with pytest.raises(ValueError):
        DCFModel(**assumptions)


def test_dcf_rejects_discount_rate_equal_to_terminal_growth():
    with pytest.raises(
        ValueError,
        match="discount_rate must be greater",
    ):
        DCFModel(
            growth_rate=0.05,
            discount_rate=0.03,
            terminal_growth=0.03,
        )


def test_dcf_rejects_discount_rate_below_terminal_growth():
    with pytest.raises(ValueError):
        DCFModel(
            growth_rate=0.05,
            discount_rate=0.02,
            terminal_growth=0.03,
        )


# =========================================================
# Cash flow projection validation
# =========================================================

@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_projection_rejects_non_finite_initial_fcf(
    dcf_model,
    value,
):
    with pytest.raises(ValueError):
        dcf_model.project_cashflows(
            initial_fcf=value,
        )


@pytest.mark.parametrize("years", [0, -1])
def test_projection_rejects_invalid_years(
    dcf_model,
    years,
):
    with pytest.raises(ValueError):
        dcf_model.project_cashflows(
            initial_fcf=100.0,
            years=years,
        )


@pytest.mark.parametrize("years", [1.5, "5", True])
def test_projection_rejects_non_integer_years(
    dcf_model,
    years,
):
    with pytest.raises(TypeError):
        dcf_model.project_cashflows(
            initial_fcf=100.0,
            years=years,
        )


def test_projection_rejects_non_finite_calculated_cashflow():
    model = DCFModel(
        growth_rate=1e308,
        discount_rate=0.10,
        terminal_growth=0.03,
    )

    with pytest.raises(ValueError):
        model.project_cashflows(
            initial_fcf=1e308,
            years=2,
        )


# =========================================================
# Present value validation
# =========================================================

def test_present_value_rejects_empty_cashflows(dcf_model):
    with pytest.raises(ValueError):
        dcf_model.calculate_present_value([])


def test_present_value_rejects_invalid_cashflow_type(dcf_model):
    with pytest.raises(TypeError):
        dcf_model.calculate_present_value("100")


@pytest.mark.parametrize(
    "cashflow",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_present_value_rejects_non_finite_cashflows(
    dcf_model,
    cashflow,
):
    with pytest.raises(ValueError):
        dcf_model.calculate_present_value([100.0, cashflow])


# =========================================================
# Terminal value validation
# =========================================================

@pytest.mark.parametrize(
    "cashflow",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_terminal_value_rejects_non_finite_cashflow(
    dcf_model,
    cashflow,
):
    with pytest.raises(ValueError):
        dcf_model.calculate_terminal_value(cashflow)


def test_terminal_value_calculation(dcf_model):
    result = dcf_model.calculate_terminal_value(
        final_cashflow=100.0,
    )

    expected = (100.0 * 1.03) / (0.10 - 0.03)

    assert result == pytest.approx(expected)


# =========================================================
# Full DCF input validation
# =========================================================

@pytest.mark.parametrize(
    "fcf",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_dcf_rejects_non_finite_free_cash_flow(
    dcf_model,
    fcf,
):
    with pytest.raises(ValueError):
        dcf_model.calculate(
            free_cash_flow=fcf,
            shares_outstanding=10.0,
        )


@pytest.mark.parametrize(
    "shares",
    [
        0,
        -1,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_dcf_rejects_invalid_shares_outstanding(
    dcf_model,
    shares,
):
    with pytest.raises(ValueError):
        dcf_model.calculate(
            free_cash_flow=100.0,
            shares_outstanding=shares,
        )


def test_dcf_rejects_boolean_financial_inputs(dcf_model):
    with pytest.raises(TypeError):
        dcf_model.calculate(
            free_cash_flow=True,
            shares_outstanding=10.0,
        )

    with pytest.raises(TypeError):
        dcf_model.calculate(
            free_cash_flow=100.0,
            shares_outstanding=False,
        )
