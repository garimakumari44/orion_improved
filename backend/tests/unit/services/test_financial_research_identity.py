import pytest

from app.agents.base.agent_context import AgentContext
from app.financial.providers.provider_manager import FinancialProviderManager
from app.services.financial_research_service import FinancialResearchService


class FakeFinancialProviderManager(FinancialProviderManager):
    def __init__(self, response):
        self.response = response

    async def get_financial_data(self, *, company=None, ticker=None, provider="yahoo_finance"):
        return self.response


@pytest.fixture
def context():
    return AgentContext(
        research_id="research-1",
        company_id=1,
        company="Apple Inc.",
        ticker="AAPL",
        industry="Technology",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("identity_field", ["ticker", "symbol", "stock_symbol"])
async def test_rejects_conflicting_provider_ticker(context, identity_field):
    service = FinancialResearchService(
        provider_manager=FakeFinancialProviderManager(
            {identity_field: "MSFT"}
        )
    )

    with pytest.raises(ValueError, match="ticker.*mismatch|mismatch.*ticker"):
        await service.get_financial_data(context=context)


@pytest.mark.asyncio
async def test_accepts_case_insensitive_matching_provider_ticker(context):
    service = FinancialResearchService(
        provider_manager=FakeFinancialProviderManager(
            {"ticker": "aapl"}
        )
    )

    result = await service.get_financial_data(context=context)

    assert result["ticker"] == "AAPL"


@pytest.mark.asyncio
async def test_allows_missing_provider_ticker_metadata(context):
    service = FinancialResearchService(
        provider_manager=FakeFinancialProviderManager({})
    )

    result = await service.get_financial_data(context=context)

    assert result["ticker"] == "AAPL"

@pytest.mark.asyncio
async def test_preserves_financial_observation_provenance(context):
    observation = {
        "metric": "market_cap",
        "value": 3_000_000_000_000,
        "ticker": "AAPL",
        "provider": "yahoo_finance",
        "operation": "overview",
        "source_id": "yahoo_finance:AAPL:overview:retrieval-123",
        "retrieval_id": "retrieval-123",
        "source_url": "https://finance.yahoo.com/quote/AAPL/",
        "retrieved_at": "2026-12-24T00:00:00+00:00",
    }

    service = FinancialResearchService(
        provider_manager=FakeFinancialProviderManager(
            {
                "ticker": "AAPL",
                "financial_observations": [observation],
            }
        )
    )

    result = await service.get_financial_data(context=context)

    assert result["financial_observations"] == [observation]


def test_agent_result_preserves_financial_observation_provenance(context):
    from app.agents.financial.agent import FinancialAnalysisAgent

    observation = {
        "metric": "market_cap",
        "value": 3_000_000_000_000,
        "ticker": "AAPL",
        "provider": "yahoo_finance",
        "operation": "overview",
        "source_id": "yahoo_finance:AAPL:overview:retrieval-123",
        "retrieval_id": "retrieval-123",
    }
    financial_data = {
        "ticker": "AAPL",
        "financial_observations": [observation],
    }

    result = FinancialAnalysisAgent._build_result_data(
        context=context,
        financial_data=financial_data,
    )

    assert result["financial_data"]["financial_observations"] == [observation]
    assert result["financial_observations"] == [observation]
def test_normalize_statement_preserves_valid_dict():
    statement = {
        "Total Revenue": {"2025-12-31": 1000},
        "currency": "USD",
        "scale": "thousands",
    }

    result = FinancialResearchService._normalize_statement(
        statement,
        "income_statement",
    )

    assert result == statement


def test_normalize_statement_filters_non_dict_list_rows():
    valid_row = {
        "metric": "total_revenue",
        "value": 1000,
        "reporting_period": "2025-12-31",
        "currency": "USD",
        "scale": "thousands",
    }

    result = FinancialResearchService._normalize_statement(
        [valid_row, None, "invalid", 123, []],
        "income_statement",
    )

    assert result == [valid_row]


def test_normalize_statement_preserves_missing_values():
    row = {
        "metric": "net_income",
        "value": None,
        "reporting_period": "2025-12-31",
    }

    result = FinancialResearchService._normalize_statement(
        [row],
        "income_statement",
    )

    assert result == [row]


def test_normalize_statement_handles_invalid_container():
    result = FinancialResearchService._normalize_statement(
        "not-a-statement",
        "income_statement",
    )

    assert result == []

@pytest.mark.asyncio
async def test_preserves_statement_status_from_provider(context):
    statement_status = {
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

    service = FinancialResearchService(
        provider_manager=FakeFinancialProviderManager({
            "ticker": "AAPL",
            "statement_status": statement_status,
        })
    )

    result = await service.get_financial_data(context=context)

    assert result["statement_status"] == statement_status


def test_agent_result_preserves_statement_status(context):
    from app.agents.financial.agent import FinancialAnalysisAgent

    statement_status = {
        "income_statement": {
            "present": True,
            "valid": True,
            "row_count": 3,
        },
        "balance_sheet": {
            "present": True,
            "valid": True,
            "row_count": 2,
        },
        "cash_flow_statement": {
            "present": True,
            "valid": True,
            "row_count": 1,
        },
    }

    result = FinancialAnalysisAgent._build_result_data(
        context=context,
        financial_data={
            "ticker": "AAPL",
            "statement_status": statement_status,
        },
    )

    assert result["financial_data"]["statement_status"] == statement_status
    assert result["statement_status"] == statement_status

