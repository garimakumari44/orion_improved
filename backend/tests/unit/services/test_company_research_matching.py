import pytest

from app.services.company_research_service import CompanyResearchService


@pytest.fixture
def service():
    # Test the selection method without initializing external dependencies.
    return object.__new__(CompanyResearchService)


def test_rejects_results_when_no_company_identity_matches(service):
    results = [
        {
            "company_name": "Unrelated Holdings",
            "ticker": "UNRL",
        },
        {
            "company_name": "Another Corporation",
            "ticker": "ANOT",
        },
    ]

    selected = service._select_best_result(
        results=results,
        company_name="Acme Corporation",
        ticker="ACME",
    )

    assert selected is None


def test_selects_exact_name_match_even_when_unrelated_result_is_first(service):
    unrelated = {
        "company_name": "Unrelated Holdings",
        "ticker": "UNRL",
    }
    matching = {
        "company_name": "Acme Corporation",
        "ticker": "ACME",
    }

    selected = service._select_best_result(
        results=[unrelated, matching],
        company_name="Acme Corporation",
        ticker="ACME",
    )

    assert selected is matching


def test_selects_exact_ticker_match_when_provider_name_is_missing(service):
    unrelated = {
        "company_name": "Unrelated Holdings",
        "ticker": "UNRL",
    }
    matching = {
        "ticker": "ACME",
    }

    selected = service._select_best_result(
        results=[unrelated, matching],
        company_name="Acme Corporation",
        ticker="ACME",
    )

    assert selected is matching


def test_returns_none_for_empty_provider_results(service):
    selected = service._select_best_result(
        results=[],
        company_name="Acme Corporation",
        ticker="ACME",
    )

    assert selected is None

def test_rejects_exact_ticker_match_when_company_name_conflicts(service):
    conflicting = {
        "company_name": "Unrelated Holdings",
        "ticker": "ACME",
    }

    selected = service._select_best_result(
        results=[conflicting],
        company_name="Acme Corporation",
        ticker="ACME",
    )

    assert selected is None
