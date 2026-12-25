import asyncio
from datetime import datetime

import pytest

from app.financial.providers.provider_manager import (
    FinancialProviderError,
    FinancialProviderManager,
)


def make_responses(currency="USD"):
    company = {
        "name": "Example Corporation",
        "symbol": "EXM",
    }

    if currency is not None:
        company["currency"] = currency

    return {
        "overview": {
            "success": True,
            "company": company,
            "market": {
                "current_price": 125.5,
                "volume": 1000,
            },
        },
        "financials": {
            "success": True,
            "income_statement": [
                {
                    "index": "2025-12-31",
                    "Total Revenue": 1250000,
                    "Net Income": 185000,
                    "Operating Margin": 0.18,
                    "Currency": "USD",
                }
            ],
            "balance_sheet": [
                {
                    "Date": "2025-12-31",
                    "Total Assets": 2500000,
                    "Total Debt": 400000,
                }
            ],
            "cash_flow": [
                {
                    "period": "FY2025",
                    "Operating Cash Flow": 210000,
                }
            ],
        },
        "valuation": {
            "success": True,
            "data": {
                "trailing_pe": 21.0,
                "dividend_rate": 2.5,
            },
        },
    }


class FakeYahooFinanceTool:
    def __init__(self, responses, fail_operation=None):
        self.responses = responses
        self.fail_operation = fail_operation
        self.calls = []

    def execute(self, *, ticker, operation):
        self.calls.append((ticker, operation))

        if operation == self.fail_operation:
            return {
                "success": False,
                "error": "Simulated provider failure",
            }

        return self.responses[operation]


def retrieve(manager, **kwargs):
    return asyncio.run(
        manager.get_yahoo_financial_data(**kwargs)
    )


def observation_for(result, metric):
    matches = [
        item
        for item in result["financial_observations"]
        if item["metric"] == metric
    ]
    assert len(matches) == 1
    return matches[0]


def test_successful_retrieval_preserves_metrics_and_adds_provenance():
    fake = FakeYahooFinanceTool(make_responses())
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker=" exm ")

    assert fake.calls == [
        ("EXM", "overview"),
        ("EXM", "financials"),
        ("EXM", "valuation"),
    ]

    assert result["company"] == "Example Corporation"
    assert result["company_name"] == "Example Corporation"
    assert result["ticker"] == "EXM"

    assert result["financial_metrics"] == {
        "current_price": 125.5,
        "volume": 1000,
        "trailing_pe": 21.0,
        "dividend_rate": 2.5,
    }

    assert result["sources"] == [
        {
            "provider": "yahoo_finance",
            "type": "financial_market_data",
        }
    ]

    records = result["source_records"]
    assert [record["operation"] for record in records] == [
        "overview",
        "financials",
        "valuation",
    ]

    records_by_operation = {
        record["operation"]: record for record in records
    }

    for operation, record in records_by_operation.items():
        assert record["provider"] == "yahoo_finance"
        assert record["ticker"] == "EXM"
        assert record["source_id"].startswith(
            f"yahoo_finance:EXM:{operation}:"
        )
        assert record["retrieval_id"]
        assert record["url"] == (
            "https://finance.yahoo.com/quote/EXM/"
        )

        retrieved_at = datetime.fromisoformat(
            record["retrieved_at"]
        )
        assert retrieved_at.tzinfo is not None
        assert retrieved_at.utcoffset().total_seconds() == 0

    price = observation_for(result, "current_price")
    assert price["value"] == 125.5
    assert price["unit"] == "USD"
    assert price["operation"] == "overview"
    assert price["source_id"] == (
        records_by_operation["overview"]["source_id"]
    )
    assert price["retrieval_id"] == (
        records_by_operation["overview"]["retrieval_id"]
    )

    volume = observation_for(result, "volume")
    assert volume["value"] == 1000
    assert volume["unit"] == "shares"

    dividend = observation_for(result, "dividend_rate")
    assert dividend["value"] == 2.5
    assert dividend["unit"] == "USD/share"
    assert dividend["operation"] == "valuation"
    assert dividend["source_id"] == (
        records_by_operation["valuation"]["source_id"]
    )
    assert dividend["retrieval_id"] == (
        records_by_operation["valuation"]["retrieval_id"]
    )


def test_dividend_rate_omits_currency_unit_when_currency_is_missing():
    fake = FakeYahooFinanceTool(make_responses(currency=None))
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker="EXM")

    dividend = observation_for(result, "dividend_rate")

    assert dividend["value"] == 2.5
    assert "unit" not in dividend


def test_overview_and_valuation_observations_skip_invalid_values():
    responses = make_responses()

    responses["overview"]["market"].update({
        "large_integer": 10**1000,
        "description": "Not a numeric observation",
        "missing_value": None,
        "nan_value": float("nan"),
        "infinite_value": float("inf"),
        "boolean_value": True,
    })

    responses["valuation"]["data"].update({
        "label": "Not a numeric observation",
        "missing_valuation": None,
        "nan_valuation": float("nan"),
        "infinite_valuation": float("-inf"),
        "boolean_valuation": False,
    })

    fake = FakeYahooFinanceTool(responses)
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker="EXM")
    observations = result["financial_observations"]
    metrics = {item["metric"]: item["value"] for item in observations}

    assert metrics["current_price"] == 125.5
    assert metrics["trailing_pe"] == 21.0
    assert metrics["large_integer"] == 10**1000

    invalid_metrics = {
        "description",
        "missing_value",
        "nan_value",
        "infinite_value",
        "boolean_value",
        "label",
        "missing_valuation",
        "nan_valuation",
        "infinite_valuation",
        "boolean_valuation",
    }

    assert invalid_metrics.isdisjoint(metrics)


def test_provider_failure_stops_subsequent_operations():
    fake = FakeYahooFinanceTool(
        make_responses(),
        fail_operation="financials",
    )
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    with pytest.raises(FinancialProviderError):
        retrieve(manager, ticker="EXM")

    assert fake.calls == [
        ("EXM", "overview"),
        ("EXM", "financials"),
    ]


def test_company_name_without_ticker_is_rejected_without_provider_call():
    fake = FakeYahooFinanceTool(make_responses())
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    with pytest.raises(ValueError, match="requires a ticker"):
        retrieve(manager, company="Example Corporation")

    assert fake.calls == []


def test_statement_rows_create_period_aware_numeric_observations():
    fake = FakeYahooFinanceTool(make_responses())
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker="EXM")

    observations = result["financial_observations"]

    revenue = [
        item for item in observations
        if item["metric"] == "Total Revenue"
    ]
    assert len(revenue) == 1
    assert revenue[0]["value"] == 1250000
    assert revenue[0]["statement_type"] == "income_statement"
    assert revenue[0]["reporting_period"] == "2025-12-31"
    assert revenue[0]["operation"] == "financials"

    assets = [
        item for item in observations
        if item["metric"] == "Total Assets"
    ]
    assert len(assets) == 1
    assert assets[0]["value"] == 2500000
    assert assets[0]["statement_type"] == "balance_sheet"
    assert assets[0]["reporting_period"] == "2025-12-31"

    cash_flow = [
        item for item in observations
        if item["metric"] == "Operating Cash Flow"
    ]
    assert len(cash_flow) == 1
    assert cash_flow[0]["value"] == 210000
    assert cash_flow[0]["statement_type"] == "cash_flow_statement"
    assert cash_flow[0]["reporting_period"] == "FY2025"

    # Descriptive fields and period fields must not become observations.
    assert not any(
        item["metric"] in {"Currency", "index", "Date", "period"}
        for item in observations
    )

    financials_source = next(
        record for record in result["source_records"]
        if record["operation"] == "financials"
    )

    assert revenue[0]["source_id"] == financials_source["source_id"]
    assert revenue[0]["retrieval_id"] == financials_source["retrieval_id"]
    assert revenue[0]["retrieved_at"] == financials_source["retrieved_at"]


def test_separate_retrievals_receive_distinct_snapshot_ids():
    fake = FakeYahooFinanceTool(make_responses())
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    first = retrieve(manager, ticker="EXM")
    second = retrieve(manager, ticker="EXM")

    first_ids = {
        record["retrieval_id"]
        for record in first["source_records"]
    }
    second_ids = {
        record["retrieval_id"]
        for record in second["source_records"]
    }

    assert len(first_ids) == 1
    assert len(second_ids) == 1
    assert first_ids.isdisjoint(second_ids)

    first_source_ids = {
        record["source_id"] for record in first["source_records"]
    }
    second_source_ids = {
        record["source_id"] for record in second["source_records"]
    }

    assert first_source_ids.isdisjoint(second_source_ids)


def test_statement_observations_skip_non_numeric_and_non_finite_values():
    responses = make_responses()
    responses["financials"]["income_statement"] = [
        {
            "Date": "2025-12-31",
            "Revenue": 1000,
            "Description": "Annual revenue",
            "Missing": None,
            "Invalid": float("nan"),
            "Infinite": float("inf"),
            "Boolean": True,
        }
    ]

    fake = FakeYahooFinanceTool(responses)
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker="EXM")

    statement_observations = [
        item for item in result["financial_observations"]
        if item.get("statement_type") == "income_statement"
    ]

    assert len(statement_observations) == 1
    assert statement_observations[0]["metric"] == "Revenue"
    assert statement_observations[0]["value"] == 1000
    assert statement_observations[0]["reporting_period"] == "2025-12-31"

def test_yahoo_wide_statement_rows_preserve_metric_and_reporting_period():
    responses = make_responses()

    responses["financials"]["income_statement"] = [
        {
            "index": "Total Revenue",
            "2025-12-31 00:00:00": 1000,
            "2024-12-31 00:00:00": 900,
            "2023-12-31 00:00:00": None,
            "2022-12-31 00:00:00": True,
        }
    ]

    responses["financials"]["balance_sheet"] = [
        {
            "index": "Total Assets",
            "2025-12-31 00:00:00": 5000,
        }
    ]

    responses["financials"]["cash_flow"] = [
        {
            "index": "Operating Cash Flow",
            "2025-12-31 00:00:00": 700,
        }
    ]

    fake = FakeYahooFinanceTool(responses)
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker="EXM")

    statement_observations = [
        item for item in result["financial_observations"]
        if item.get("statement_type")
    ]

    revenue = [
        item for item in statement_observations
        if item["metric"] == "Total Revenue"
    ]

    assert len(revenue) == 2
    assert {
        (item["reporting_period"], item["value"])
        for item in revenue
    } == {
        ("2025-12-31", 1000),
        ("2024-12-31", 900),
    }

    assets = [
        item for item in statement_observations
        if item["metric"] == "Total Assets"
    ]
    assert len(assets) == 1
    assert assets[0]["value"] == 5000
    assert assets[0]["reporting_period"] == "2025-12-31"
    assert assets[0]["statement_type"] == "balance_sheet"

    cash_flow = [
        item for item in statement_observations
        if item["metric"] == "Operating Cash Flow"
    ]
    assert len(cash_flow) == 1
    assert cash_flow[0]["value"] == 700
    assert cash_flow[0]["reporting_period"] == "2025-12-31"
    assert cash_flow[0]["statement_type"] == "cash_flow_statement"

    assert all(
        item["metric"] not in {
            "index",
            "2025-12-31 00:00:00",
            "2024-12-31 00:00:00",
        }
        for item in statement_observations
    )

def test_malformed_wide_statement_row_does_not_become_long_format_observation():
    responses = make_responses()
    responses["financials"]["income_statement"] = [
        {
            "index": "Revenue",
            "not-a-date": 1000,
        }
    ]

    fake = FakeYahooFinanceTool(responses)
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker="EXM")

    statement_observations = [
        item for item in result["financial_observations"]
        if item.get("statement_type") == "income_statement"
    ]

    assert statement_observations == []
from copy import deepcopy


@pytest.mark.parametrize(
    ("operation", "identity_location", "identity_field"),
    [
        ("overview", "company", "symbol"),
        ("overview", "root", "ticker"),
        ("financials", "root", "ticker"),
        ("valuation", "root", "symbol"),
    ],
)
def test_rejects_provider_response_for_different_ticker(
    operation,
    identity_location,
    identity_field,
):
    responses = make_responses()
    response = responses[operation]

    if identity_location == "company":
        response["company"][identity_field] = "OTHER"
    else:
        response[identity_field] = "OTHER"

    fake = FakeYahooFinanceTool(responses)
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    with pytest.raises(
        FinancialProviderError,
        match="ticker|symbol|identity",
    ):
        retrieve(manager, ticker="EXM")

    assert fake.calls[-1] == ("EXM", operation)
    assert len(fake.calls) == (
        ["overview", "financials", "valuation"].index(operation) + 1
    )


@pytest.mark.parametrize(
    ("operation", "identity_location", "identity_field"),
    [
        ("overview", "company", "symbol"),
        ("overview", "root", "ticker"),
        ("financials", "root", "ticker"),
        ("valuation", "root", "symbol"),
    ],
)
def test_accepts_matching_provider_ticker_case_insensitively(
    operation,
    identity_location,
    identity_field,
):
    responses = make_responses()
    response = responses[operation]

    if identity_location == "company":
        response["company"][identity_field] = "exm"
    else:
        response[identity_field] = "exm"

    fake = FakeYahooFinanceTool(responses)
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker="EXM")

    assert result["ticker"] == "EXM"


def test_allows_missing_operation_ticker_metadata():
    responses = make_responses()
    responses["financials"].pop("ticker", None)
    responses["financials"].pop("symbol", None)
    responses["valuation"].pop("ticker", None)
    responses["valuation"].pop("symbol", None)

    fake = FakeYahooFinanceTool(responses)
    manager = FinancialProviderManager(yahoo_finance_tool=fake)

    result = retrieve(manager, ticker="EXM")

    assert result["ticker"] == "EXM"

def test_statement_observations_preserve_row_currency_and_scale():
    responses = make_responses()
    responses["financials"]["income_statement"] = [
        {
            "Date": "2025-12-31",
            "Currency": "EUR",
            "Scale": "millions",
            "Revenue": 12.5,
        }
    ]

    manager = FinancialProviderManager(
        yahoo_finance_tool=FakeYahooFinanceTool(responses)
    )
    result = retrieve(manager, ticker="EXM")

    revenue = observation_for(result, "Revenue")
    assert revenue["currency"] == "EUR"
    assert revenue["scale"] == "millions"


def test_long_format_statement_period_normalizes_iso_timestamp():
    responses = make_responses()
    responses["financials"]["income_statement"] = [
        {
            "Date": "2025-12-31T00:00:00Z",
            "Revenue": 1000,
        }
    ]

    manager = FinancialProviderManager(
        yahoo_finance_tool=FakeYahooFinanceTool(responses)
    )
    result = retrieve(manager, ticker="EXM")

    revenue = observation_for(result, "Revenue")
    assert revenue["reporting_period"] == "2025-12-31"


def test_statement_status_distinguishes_missing_empty_invalid_and_populated():
    responses = make_responses()
    responses["financials"].pop("income_statement")
    responses["financials"]["balance_sheet"] = []
    responses["financials"]["cash_flow"] = "invalid"

    manager = FinancialProviderManager(
        yahoo_finance_tool=FakeYahooFinanceTool(responses)
    )
    result = retrieve(manager, ticker="EXM")

    assert result["statement_status"] == {
        "income_statement": {
            "present": False,
            "valid": False,
            "row_count": None,
        },
        "balance_sheet": {
            "present": True,
            "valid": True,
            "row_count": 0,
        },
        "cash_flow_statement": {
            "present": True,
            "valid": False,
            "row_count": None,
        },
    }

    # Existing canonical statement fields remain backward-compatible.
    assert result["income_statement"] == []
    assert result["balance_sheet"] == []
    assert result["cash_flow_statement"] == []


def test_statement_status_reports_populated_statement_row_count():
    manager = FinancialProviderManager(
        yahoo_finance_tool=FakeYahooFinanceTool(make_responses())
    )
    result = retrieve(manager, ticker="EXM")

    assert result["statement_status"] == {
        "income_statement": {
            "present": True,
            "valid": True,
            "row_count": 1,
        },
        "balance_sheet": {
            "present": True,
            "valid": True,
            "row_count": 1,
        },
        "cash_flow_statement": {
            "present": True,
            "valid": True,
            "row_count": 1,
        },
    }


def test_market_cap_currency_is_preserved_across_overview_and_valuation():
    responses = make_responses()
    responses["overview"]["market"]["market_cap"] = 5000000000
    responses["valuation"]["data"].update({
        "market_cap": 5000000000,
        "enterprise_value": 5200000000,
    })

    manager = FinancialProviderManager(
        yahoo_finance_tool=FakeYahooFinanceTool(responses)
    )
    result = retrieve(manager, ticker="EXM")

    market_caps = [
        item for item in result["financial_observations"]
        if item["metric"] == "market_cap"
    ]

    assert len(market_caps) == 2
    assert {item["operation"] for item in market_caps} == {
        "overview",
        "valuation",
    }
    assert all(item["unit"] == "USD" for item in market_caps)

    valuation_market_cap = next(
        item for item in market_caps
        if item["operation"] == "valuation"
    )
    valuation_source = next(
        record for record in result["source_records"]
        if record["operation"] == "valuation"
    )

    assert valuation_market_cap["source_id"] == valuation_source["source_id"]
    assert valuation_market_cap["retrieval_id"] == valuation_source["retrieval_id"]

