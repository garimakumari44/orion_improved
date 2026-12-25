import pytest

from app.company_catalog.services.company_catalog_service import (
    CompanyCatalogService,
)


class FakeProviderManager:
    def __init__(self, profile):
        self.profile = profile

    async def get_company_profile(self, symbol):
        return self.profile


@pytest.fixture
def service():
    instance = object.__new__(CompanyCatalogService)
    instance.provider_manager = FakeProviderManager({
        "ticker": "MSFT.NE",
        "exchange": "NEO",
        "cik": "789019",
        "sector": "Technology",
        "website": "https://www.microsoft.com",
    })
    return instance


@pytest.mark.asyncio
async def test_profile_enrichment_preserves_existing_identity(service):
    original = {
        "name": "Microsoft Corporation",
        "ticker": "MSFT",
        "exchange": "NASDAQ",
        "cik": "789019",
    }

    result = await service._enrich_provider_result(original)

    assert result["ticker"] == "MSFT"
    assert result["exchange"] == "NASDAQ"
    assert result["cik"] == "789019"


@pytest.mark.asyncio
async def test_profile_enrichment_fills_missing_fields(service):
    original = {
        "name": "Microsoft Corporation",
        "ticker": "MSFT",
    }

    result = await service._enrich_provider_result(original)

    assert result["sector"] == "Technology"
    assert result["website"] == "https://www.microsoft.com"
    assert result["ticker"] == "MSFT"
