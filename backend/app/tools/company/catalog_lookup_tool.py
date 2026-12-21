"""Read only existing Orion company catalog (no provider calls or writes)."""
from app.db.database import AsyncSessionLocal
from app.repositories.company_repository import CompanyRepository
from app.tools.base.base_tool import BaseTool
from app.tools.base.tool_result import ToolResult


class CatalogLookupTool(BaseTool):
    def __init__(self):
        super().__init__(name="catalog_company_search", description="Search cached Orion company profiles.")

    async def execute(self, params: dict, context: dict | None = None) -> ToolResult:
        query = params.get("query")
        limit = params.get("limit", 5)
        if not isinstance(query, str) or not 2 <= len(query.strip()) <= 100 or any(c in query for c in "%_\\"):
            return ToolResult.failure(self.name, "Enter a company name or ticker (2–100 characters).")
        if type(limit) is not int or not 1 <= limit <= 10:
            return ToolResult.failure(self.name, "Limit must be between 1 and 10.")
        async with AsyncSessionLocal() as db:
            rows = await CompanyRepository(db=db).search(query=query.strip(), limit=limit, offset=0)
            fields = ("id", "name", "ticker", "exchange", "sector", "industry", "country", "website", "primary_source", "last_verified")
            records = [{key: str(value)[:500] if value is not None else None
                        for key in fields if (value := getattr(row, key, None)) is not None}
                       for row in rows]
        return ToolResult.success_result(self.name, {"results": records, "source": "Orion cached company catalog",
                                                    "note": "Cached metadata; not independently fact-checked or guaranteed current."})
