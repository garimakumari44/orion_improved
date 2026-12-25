from types import SimpleNamespace

from app.repositories.company_repository import CompanyRepository


def test_upsert_identity_conflict_rejects_candidate():
    company = SimpleNamespace(
        cik="0000789019",
        lei=None,
        figi=None,
        isin=None,
        ticker="MSFT",
        exchange="NMS",
    )

    incoming = {
        "cik": "0001652044",
        "ticker": "GOOGL",
        "exchange": "NMS",
    }

    assert CompanyRepository._has_upsert_identity_conflict(
        company, incoming
    )


def test_upsert_same_issuer_different_listing_is_not_identity_conflict():
    company = SimpleNamespace(
        cik="0000789019",
        lei=None,
        figi=None,
        isin=None,
        ticker="MSFT",
        exchange="NMS",
    )

    incoming = {
        "cik": "0000789019",
        "ticker": "MSFT.NE",
        "exchange": "NEO",
    }

    assert not CompanyRepository._has_upsert_identity_conflict(
        company, incoming
    )


def test_upsert_merge_preserves_existing_listing():
    company = SimpleNamespace(
        cik="0000789019",
        lei=None,
        figi=None,
        isin=None,
        ticker="MSFT",
        exchange="NMS",
        name="Microsoft Corporation",
        industry=None,
    )

    incoming = {
        "cik": "0000789019",
        "ticker": "MSFT.NE",
        "exchange": "NEO",
        "name": "Microsoft Corporation",
        "industry": "Software",
    }

    CompanyRepository._merge_upsert_into_model(company, incoming)

    assert company.ticker == "MSFT"
    assert company.exchange == "NMS"
    assert company.industry == "Software"



def test_none_identifier_normalizes_to_empty_string():
    assert CompanyRepository._normalize_identifier("cik", None) == ""
