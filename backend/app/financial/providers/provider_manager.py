"""
app/financial/providers/provider_manager.py

Financial Provider Manager.

Responsibilities
----------------

- Register financial providers.
- Select financial providers.
- Execute normalized financial-data requests.
- Provide Yahoo Finance through YahooFinanceTool.
- Keep provider/tool orchestration outside agents.

Architecture
------------

FinancialResearchService
        |
        v
FinancialProviderManager
        |
        +----------------------+
        |                      |
        v                      v
FinancialProvider       YahooFinanceTool
        |                      |
        v                      v
   External APIs            yfinance

Important
---------

This manager does NOT:

- create AgentContext
- execute agents
- create tasks
- manage ExecutionEngine
- access ResearchRepository
- contain research-agent logic
- resolve canonical Company records
- perform industry research
- construct domain services
"""

from __future__ import annotations

import inspect
import logging
import math
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any

from app.financial.providers.base import BaseProvider
from app.tools.market.yahoo_finance_tool import YahooFinanceTool


logger = logging.getLogger(__name__)


# ============================================================================
# Exceptions
# ============================================================================


class FinancialProviderError(Exception):
    """
    Base exception for financial provider failures.
    """


class FinancialProviderNotFoundError(FinancialProviderError):
    """
    Raised when a requested financial provider is unavailable.
    """


# ============================================================================
# Financial Provider Manager
# ============================================================================


class FinancialProviderManager:
    """
    Central financial-provider manager.

    The manager exposes Yahoo Finance through YahooFinanceTool
    and supports additional FinancialProvider implementations.

    The manager owns provider/tool orchestration only.

    It does not own:

        AgentContext
        AgentManager
        ExecutionEngine
        ResearchRepository
        CompanyRepository
        IndustryResearchService
        CompanyResearchService
    """

    # ========================================================================
    # Initialization
    # ========================================================================

    def __init__(
        self,
        *,
        yahoo_finance_tool: YahooFinanceTool | None = None,
    ) -> None:
        """
        Initialize the financial provider manager.

        Parameters
        ----------
        yahoo_finance_tool:
            Optional YahooFinanceTool instance.

            Dependency injection is supported so tests and alternative
            implementations can provide their own tool.
        """

        self.yahoo_finance_tool = (
            yahoo_finance_tool
            if yahoo_finance_tool is not None
            else YahooFinanceTool()
        )

        self._providers: dict[
            str,
            BaseProvider,
        ] = {}

    # ========================================================================
    # Provider Registration
    # ========================================================================

    def register(
        self,
        provider: BaseProvider,
    ) -> None:
        """
        Register a financial provider.

        Parameters
        ----------
        provider:
            Financial provider implementation.

        Raises
        ------
        TypeError
            If the supplied object is not a BaseProvider.

        ValueError
            If the provider name is empty.
        """

        if not isinstance(provider, BaseProvider):
            raise TypeError(
                "Provider must inherit from BaseProvider."
            )

        name = getattr(
            provider,
            "name",
            None,
        )

        if not isinstance(name, str):
            raise TypeError(
                "Financial provider must define a string 'name'."
            )

        name = name.strip().lower()

        if not name:
            raise ValueError(
                "Financial provider name cannot be empty."
            )

        self._providers[name] = provider

        logger.info(
            "Financial provider registered | provider=%s",
            name,
        )

    # ========================================================================
    # Provider Lookup
    # ========================================================================

    def get_provider(
        self,
        name: str,
    ) -> BaseProvider:
        """
        Return a registered provider.
        """

        if not name:
            raise ValueError(
                "Provider name is required."
            )

        normalized_name = name.strip().lower()

        provider = self._providers.get(
            normalized_name
        )

        if provider is None:
            raise FinancialProviderNotFoundError(
                f"Financial provider '{normalized_name}' "
                f"is not registered. "
                f"Available providers: "
                f"{self.list_providers()}"
            )

        return provider

    # ========================================================================
    # Provider Existence
    # ========================================================================

    def has_provider(
        self,
        name: str,
    ) -> bool:
        """
        Check whether a financial provider is registered.
        """

        if not name:
            return False

        return (
            name.strip().lower()
            in self._providers
        )

    # ========================================================================
    # Provider Listing
    # ========================================================================

    def list_providers(self) -> list[str]:
        """
        Return registered provider names.
        """

        return sorted(
            self._providers.keys()
        )

    # ========================================================================
    # Capability Lookup
    # ========================================================================

    def get_provider_for_capability(
        self,
        capability: str,
    ) -> BaseProvider:
        """
        Find the first registered provider supporting
        the requested capability.
        """

        if not capability:
            raise ValueError(
                "Capability is required."
            )

        normalized_capability = (
            capability.strip().lower()
        )

        if not normalized_capability:
            raise ValueError(
                "Capability cannot be empty."
            )

        for provider in self._providers.values():
            try:
                supports = getattr(
                    provider,
                    "supports",
                    None,
                )

                if not callable(supports):
                    continue

                if supports(
                    normalized_capability
                ):
                    return provider

            except Exception:
                logger.exception(
                    "Financial provider capability check failed | "
                    "provider=%s | capability=%s",
                    getattr(
                        provider,
                        "name",
                        provider.__class__.__name__,
                    ),
                    normalized_capability,
                )

        raise FinancialProviderError(
            "No financial provider supports "
            f"capability '{normalized_capability}'."
        )

    # ========================================================================
    # Yahoo Finance
    # ========================================================================

    async def get_yahoo_financial_data(
        self,
        *,
        company: str | None = None,
        ticker: str | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve normalized financial data from Yahoo Finance.

        YahooFinanceTool is responsible for communication with
        Yahoo/yfinance.

        This manager is responsible for:

        1. Resolving/validating the ticker.
        2. Executing required Yahoo operations.
        3. Validating tool responses.
        4. Normalizing responses into the canonical
           financial-data contract.
        """

        resolved_ticker = self._resolve_ticker(
            company=company,
            ticker=ticker,
        )

        if not resolved_ticker:
            raise ValueError(
                "Yahoo Finance requires a ticker symbol."
            )

        logger.info(
            "Yahoo Finance request started | "
            "company=%r | ticker=%r",
            company,
            resolved_ticker,
        )

        # One identity groups all source records from this retrieval.
        retrieval_id = uuid4().hex

        # Record retrieval time separately for each validated operation.
        retrieved_at: dict[str, str] = {}

        # --------------------------------------------------------------------
        # Overview
        # --------------------------------------------------------------------

        overview = await self._execute_yahoo_tool(
            ticker=resolved_ticker,
            operation="overview",
        )

        self._raise_if_failed(
            result=overview,
            operation="overview",
            ticker=resolved_ticker,
        )

        retrieved_at["overview"] = datetime.now(
            timezone.utc
        ).isoformat()

        # --------------------------------------------------------------------
        # Financial Statements
        # --------------------------------------------------------------------

        financials = await self._execute_yahoo_tool(
            ticker=resolved_ticker,
            operation="financials",
        )

        self._raise_if_failed(
            result=financials,
            operation="financials",
            ticker=resolved_ticker,
        )

        retrieved_at["financials"] = datetime.now(
            timezone.utc
        ).isoformat()

        # --------------------------------------------------------------------
        # Valuation
        # --------------------------------------------------------------------

        valuation = await self._execute_yahoo_tool(
            ticker=resolved_ticker,
            operation="valuation",
        )

        self._raise_if_failed(
            result=valuation,
            operation="valuation",
            ticker=resolved_ticker,
        )

        retrieved_at["valuation"] = datetime.now(
            timezone.utc
        ).isoformat()

        # --------------------------------------------------------------------
        # Normalize
        # --------------------------------------------------------------------

        normalized = self._normalize_yahoo_response(
            company=company,
            ticker=resolved_ticker,
            overview=overview,
            financials=financials,
            valuation=valuation,
            retrieved_at=retrieved_at,
            retrieval_id=retrieval_id,
        )

        logger.info(
            "Yahoo Finance request completed | "
            "company=%r | ticker=%r",
            company,
            resolved_ticker,
        )

        return normalized

    # ========================================================================
    # Yahoo Tool Execution
    # ========================================================================

    async def _execute_yahoo_tool(
        self,
        *,
        ticker: str,
        operation: str,
    ) -> Any:
        """
        Execute YahooFinanceTool safely.

        Supports both synchronous and asynchronous execute()
        implementations.
        """

        try:
            result = self.yahoo_finance_tool.execute(
                ticker=ticker,
                operation=operation,
            )

            if inspect.isawaitable(result):
                result = await result

            return result

        except FinancialProviderError:
            raise

        except Exception as exc:
            logger.exception(
                "Yahoo Finance tool execution failed | "
                "ticker=%s | operation=%s",
                ticker,
                operation,
            )

            raise FinancialProviderError(
                f"Yahoo Finance {operation} failed "
                f"for {ticker}: {exc}"
            ) from exc

    # ========================================================================
    # Generic Financial Data API
    # ========================================================================

    async def get_financial_data(
        self,
        *,
        company: str | None = None,
        ticker: str | None = None,
        provider: str = "yahoo_finance",
    ) -> dict[str, Any]:
        """
        Canonical financial-data entry point.

        Yahoo Finance is the default provider.

        Additional registered providers can be introduced without
        changing FinancialResearchService.
        """

        normalized_provider = (
            provider.strip().lower()
            if provider
            else "yahoo_finance"
        )

        # --------------------------------------------------------------------
        # Canonical Yahoo Finance path
        # --------------------------------------------------------------------

        if normalized_provider in {
            "yahoo",
            "yahoo_finance",
            "yfinance",
        }:
            return await self.get_yahoo_financial_data(
                company=company,
                ticker=ticker,
            )

        # --------------------------------------------------------------------
        # Registered providers
        # --------------------------------------------------------------------

        if not self.has_provider(
            normalized_provider
        ):
            raise FinancialProviderNotFoundError(
                f"Financial provider '{normalized_provider}' "
                f"is not available. "
                f"Available providers: "
                f"{self.list_providers()}"
            )

        registered_provider = self.get_provider(
            normalized_provider
        )

        get_financial_data = getattr(
            registered_provider,
            "get_financial_data",
            None,
        )

        if not callable(get_financial_data):
            raise FinancialProviderError(
                f"Financial provider "
                f"'{normalized_provider}' does not implement "
                "get_financial_data()."
            )

        try:
            result = get_financial_data(
                company=company,
                ticker=ticker,
            )

            if inspect.isawaitable(result):
                result = await result

            if not isinstance(result, dict):
                raise FinancialProviderError(
                    f"Financial provider "
                    f"'{normalized_provider}' returned "
                    "invalid data."
                )

            return result

        except FinancialProviderError:
            raise

        except Exception as exc:
            logger.exception(
                "Financial provider failed | "
                "provider=%s | company=%r | ticker=%r",
                normalized_provider,
                company,
                ticker,
            )

            raise FinancialProviderError(
                f"Financial provider "
                f"'{normalized_provider}' failed: {exc}"
            ) from exc

    # ========================================================================
    # Ticker Resolution
    # ========================================================================

    @staticmethod
    def _resolve_ticker(
        *,
        company: str | None,
        ticker: str | None,
    ) -> str | None:
        """
        Resolve the ticker.

        This manager intentionally does not guess ticker symbols
        from arbitrary company names.

        Canonical ticker resolution should happen upstream,
        normally through Company/ResearchService.
        """

        if ticker:
            normalized = ticker.strip().upper()

            if normalized:
                return normalized

        if company:
            logger.warning(
                "Company supplied without ticker. "
                "Ticker resolution should happen upstream | "
                "company=%r",
                company,
            )

        return None

    # ========================================================================
    # Error Handling
    # ========================================================================

    @staticmethod
    def _validate_response_identity(
        *,
        result: dict[str, Any],
        operation: str,
        ticker: str,
    ) -> None:
        """
        Reject Yahoo responses that explicitly identify another ticker.

        Missing identity metadata is tolerated for compatibility.
        The requested ticker remains the canonical output identity.
        """

        company_data = result.get("company")
        if not isinstance(company_data, dict):
            company_data = {}

        identity_fields = (
            ("ticker", result.get("ticker")),
            ("symbol", result.get("symbol")),
            ("company.ticker", company_data.get("ticker")),
            ("company.symbol", company_data.get("symbol")),
        )

        expected = ticker.strip().upper()

        for field, raw_value in identity_fields:
            if raw_value is None:
                continue

            actual = str(raw_value).strip().upper()
            if not actual:
                continue

            if actual != expected:
                raise FinancialProviderError(
                    f"Yahoo Finance {operation} identity mismatch: "
                    f"requested ticker {expected}, but response "
                    f"{field} identifies {actual}."
                )

    @staticmethod
    def _raise_if_failed(
        *,
        result: Any,
        operation: str,
        ticker: str,
    ) -> None:
        """
        Convert YahooFinanceTool failures into
        FinancialProviderError.
        """

        if not isinstance(
            result,
            dict,
        ):
            raise FinancialProviderError(
                f"Yahoo Finance returned invalid data "
                f"for {ticker} during {operation}."
            )

        if result.get("success") is False:
            error = result.get(
                "error",
                "Unknown Yahoo Finance error.",
            )

            raise FinancialProviderError(
                f"Yahoo Finance {operation} failed "
                f"for {ticker}: {error}"
            )

        FinancialProviderManager._validate_response_identity(
            result=result,
            operation=operation,
            ticker=ticker,
        )

    # ========================================================================
    # Yahoo Response Normalization
    # ========================================================================

    @staticmethod
    def _build_yahoo_provenance(
        *,
        company_name: str,
        ticker: str,
        overview: dict[str, Any],
        financials: dict[str, Any],
        valuation: dict[str, Any],
        retrieved_at: dict[str, str],
        retrieval_id: str,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Build operation-level source records and metric observations.

        Retrieval timestamps describe when Orion received the responses.
        They are not Yahoo publication timestamps.

        The Yahoo quote URL identifies the source page, not a
        metric-specific citation or reporting-period document.
        """

        source_url = f"https://finance.yahoo.com/quote/{ticker}/"

        source_records: list[dict[str, Any]] = []
        source_ids: dict[str, str] = {}

        for operation in ("overview", "financials", "valuation"):
            source_id = (
                f"yahoo_finance:{ticker}:{operation}:{retrieval_id}"
            )
            source_ids[operation] = source_id

            source_records.append({
                "source_id": source_id,
                "provider": "yahoo_finance",
                "operation": operation,
                "ticker": ticker,
                "retrieval_id": retrieval_id,
                "url": source_url,
                "retrieved_at": retrieved_at[operation],
            })

        observations: list[dict[str, Any]] = []

        overview_data = (
            overview.get("company", {})
            if isinstance(overview, dict)
            else {}
        )
        currency = (
            overview_data.get("currency")
            if isinstance(overview_data, dict)
            else None
        )

        def is_finite_numeric(value: Any) -> bool:
            """Accept finite numeric values, excluding booleans."""
            if isinstance(value, bool):
                return False
            if isinstance(value, int):
                return True
            return isinstance(value, float) and math.isfinite(value)

        def append_observations(
            values: Any,
            *,
            operation: str,
            units: dict[str, str],
        ) -> None:
            if not isinstance(values, dict):
                return

            for metric, value in values.items():
                if not is_finite_numeric(value):
                    continue

                observation = {
                    "metric": str(metric),
                    "value": value,
                    "entity": company_name,
                    "ticker": ticker,
                    "provider": "yahoo_finance",
                    "operation": operation,
                    "source_id": source_ids[operation],
                    "source_url": source_url,
                    "retrieved_at": retrieved_at[operation],
                    "retrieval_id": retrieval_id,
                }

                unit = units.get(str(metric))
                if unit == "currency" and currency:
                    observation["unit"] = currency
                elif unit == "currency_per_share" and currency:
                    observation["unit"] = f"{currency}/share"
                elif unit and unit not in ("currency", "currency_per_share"):
                    observation["unit"] = unit

                observations.append(observation)

        market_units = {
            "current_price": "currency",
            "previous_close": "currency",
            "open": "currency",
            "day_high": "currency",
            "day_low": "currency",
            "52_week_high": "currency",
            "52_week_low": "currency",
            "market_cap": "currency",
            "volume": "shares",
            "average_volume": "shares",
        }

        valuation_units = {
            "market_cap": "currency",
            "pe_ratio": "multiple",
            "forward_pe": "multiple",
            "price_to_book": "multiple",
            "price_to_sales": "multiple",
            "enterprise_value": "currency",
            "ev_to_revenue": "multiple",
            "ev_to_ebitda": "multiple",
            "trailing_pe": "multiple",
            "peg_ratio": "multiple",
            "enterprise_to_revenue": "multiple",
            "enterprise_to_ebitda": "multiple",
            "profit_margin": "ratio",
            "operating_margin": "ratio",
            "return_on_assets": "ratio",
            "return_on_equity": "ratio",
            "dividend_yield": "ratio",
            "dividend_rate": "currency_per_share",
            "earnings_growth": "ratio",
            "revenue_growth": "ratio",
        }

        overview_market = (
            overview.get("market", {})
            if isinstance(overview, dict)
            else {}
        )
        overview_valuation = (
            overview.get("valuation", {})
            if isinstance(overview, dict)
            else {}
        )
        valuation_data = (
            valuation.get("data", {})
            if isinstance(valuation, dict)
            else {}
        )

        append_observations(
            overview_market,
            operation="overview",
            units=market_units,
        )
        append_observations(
            overview_valuation,
            operation="overview",
            units=valuation_units,
        )
        append_observations(
            valuation_data,
            operation="valuation",
            units=valuation_units,
        )

        # Financial statements may arrive in either long or wide format.
        # Long: {"Date": "2025-12-31", "Revenue": 1000}
        # Wide: {"index": "Revenue", "2025-12-31 00:00:00": 1000}

        financial_data = (
            financials
            if isinstance(financials, dict)
            else {}
        )

        statement_sources = (
            ("income_statement", "income_statement"),
            ("balance_sheet", "balance_sheet"),
            ("cash_flow", "cash_flow_statement"),
        )

        period_field_names = {
            "date",
            "index",
            "period",
            "report date",
            "reporting date",
            "fiscal period",
            "fiscal date ending",
            "end date",
            "as of date",
        }

        statement_metadata_field_names = {
            "currency",
            "scale",
            "unit",
            "units",
        }

        def parse_period_column(field_name: Any) -> str | None:
            """Recognize date-valued column labels used by wide statements."""
            if not isinstance(field_name, str):
                return None

            candidate = field_name.strip()
            if not candidate:
                return None

            try:
                parsed = datetime.fromisoformat(
                    candidate.replace("Z", "+00:00")
                )
            except ValueError:
                return None

            return parsed.date().isoformat()

        def append_statement_observation(
            *,
            metric: str,
            value: Any,
            statement_type: str,
            reporting_period: str | None,
            currency: str | None = None,
            scale: str | None = None,
        ) -> None:
            if not is_finite_numeric(value):
                return

            observation = {
                "metric": metric,
                "value": value,
                "entity": company_name,
                "ticker": ticker,
                "provider": "yahoo_finance",
                "operation": "financials",
                "source_id": source_ids["financials"],
                "source_url": source_url,
                "retrieved_at": retrieved_at["financials"],
                "retrieval_id": retrieval_id,
                "statement_type": statement_type,
            }

            if reporting_period is not None:
                observation["reporting_period"] = reporting_period

            if currency:
                observation["currency"] = currency

            if scale:
                observation["scale"] = scale

            observations.append(observation)

        for response_key, statement_type in statement_sources:
            rows = financial_data.get(response_key, [])

            if not isinstance(rows, list):
                continue

            for row in rows:
                if not isinstance(row, dict):
                    continue

                # Yahoo wide format: "index" is the metric label and
                # date-like column names identify individual periods.
                index_field = next(
                    (
                        field_name
                        for field_name in row
                        if str(field_name).strip().lower() == "index"
                    ),
                    None,
                )

                date_columns = [
                    (field_name, parse_period_column(field_name))
                    for field_name in row
                ]
                date_columns = [
                    (field_name, period)
                    for field_name, period in date_columns
                    if period is not None
                ]

                metric_label = row.get(index_field) if index_field is not None else None

                row_currency = next(
                    (
                        str(value).strip().upper()
                        for field, value in row.items()
                        if str(field).strip().lower() == "currency"
                        and value is not None
                        and str(value).strip()
                    ),
                    None,
                )
                row_scale = next(
                    (
                        str(value).strip().lower()
                        for field, value in row.items()
                        if str(field).strip().lower() == "scale"
                        and value is not None
                        and str(value).strip()
                    ),
                    None,
                )

                if (
                    isinstance(metric_label, str)
                    and metric_label.strip()
                    and date_columns
                ):
                    for field_name, reporting_period in date_columns:
                        append_statement_observation(
                            metric=metric_label.strip(),
                            value=row[field_name],
                            statement_type=statement_type,
                            reporting_period=reporting_period,
                            currency=row_currency,
                            scale=row_scale,
                        )

                    continue

                # An index value that is a metric label identifies a
                # wide-format row. Without valid period columns, do not
                # reinterpret its remaining columns as long-format metrics.
                if (
                    index_field is not None
                    and isinstance(metric_label, str)
                    and metric_label.strip()
                    and parse_period_column(metric_label) is None
                ):
                    continue

                # Existing long-format handling remains unchanged.
                reporting_period = None

                for field_name, field_value in row.items():
                    normalized_field = (
                        str(field_name)
                        .strip()
                        .lower()
                        .replace("_", " ")
                    )

                    if normalized_field in period_field_names:
                        if field_value is not None:
                            raw_period = str(field_value).strip()
                            reporting_period = (
                                parse_period_column(raw_period) or raw_period
                            )
                            break

                for metric, value in row.items():
                    normalized_metric = (
                        str(metric)
                        .strip()
                        .lower()
                        .replace("_", " ")
                    )

                    if (
                        normalized_metric in period_field_names
                        or normalized_metric in statement_metadata_field_names
                    ):
                        continue

                    append_statement_observation(
                        metric=str(metric),
                        value=value,
                        statement_type=statement_type,
                        reporting_period=reporting_period,
                        currency=row_currency,
                        scale=row_scale,
                    )

        return source_records, observations

    @staticmethod
    def _normalize_yahoo_response(
        *,
        company: str | None,
        ticker: str,
        overview: dict[str, Any],
        financials: dict[str, Any],
        valuation: dict[str, Any],
        retrieved_at: dict[str, str],
        retrieval_id: str,
    ) -> dict[str, Any]:
        """
        Normalize YahooFinanceTool responses into the
        canonical financial-data structure.
        """

        # --------------------------------------------------------------------
        # Overview
        # --------------------------------------------------------------------

        overview_data = (
            overview.get("company", {})
            if isinstance(overview, dict)
            else {}
        )

        market_data = (
            overview.get("market", {})
            if isinstance(overview, dict)
            else {}
        )

        # --------------------------------------------------------------------
        # Valuation
        # --------------------------------------------------------------------

        valuation_data = (
            valuation.get("data", {})
            if isinstance(valuation, dict)
            else {}
        )

        # --------------------------------------------------------------------
        # Financial Statements
        # --------------------------------------------------------------------

        financials_data = (
            financials
            if isinstance(financials, dict)
            else {}
        )

        income_statement = financials_data.get(
            "income_statement",
            [],
        )

        balance_sheet = financials_data.get(
            "balance_sheet",
            [],
        )

        cash_flow_statement = financials_data.get(
            "cash_flow",
            [],
        )

        # --------------------------------------------------------------------
        # Statement availability metadata
        # --------------------------------------------------------------------

        statement_status = {}

        for output_name, source_name in (
            ("income_statement", "income_statement"),
            ("balance_sheet", "balance_sheet"),
            ("cash_flow_statement", "cash_flow"),
        ):
            present = source_name in financials_data
            value = financials_data.get(source_name)

            valid = isinstance(value, (dict, list))

            statement_status[output_name] = {
                "present": present,
                "valid": valid,
                "row_count": len(value) if isinstance(value, list) else None,
            }

        # --------------------------------------------------------------------
        # Defensive normalization
        # --------------------------------------------------------------------

        if not isinstance(
            overview_data,
            dict,
        ):
            overview_data = {}

        if not isinstance(
            market_data,
            dict,
        ):
            market_data = {}

        if not isinstance(
            valuation_data,
            dict,
        ):
            valuation_data = {}

        if not isinstance(
            income_statement,
            (dict, list),
        ):
            income_statement = []

        if not isinstance(
            balance_sheet,
            (dict, list),
        ):
            balance_sheet = []

        if not isinstance(
            cash_flow_statement,
            (dict, list),
        ):
            cash_flow_statement = []

        # --------------------------------------------------------------------
        # Company Identity
        # --------------------------------------------------------------------

        company_name = (
            overview_data.get("name")
            or company
            or ticker
        )

        # All operation-level identities were validated before
        # normalization. Preserve the requested canonical ticker.
        resolved_symbol = ticker.strip().upper()

        # --------------------------------------------------------------------
        # Provenance
        # --------------------------------------------------------------------

        source_records, financial_observations = (
            FinancialProviderManager._build_yahoo_provenance(
                company_name=company_name,
                ticker=resolved_symbol,
                overview=overview,
                financials=financials_data,
                valuation=valuation,
                retrieved_at=retrieved_at,
                retrieval_id=retrieval_id,
            )
        )

        # --------------------------------------------------------------------
        # Canonical Response
        # --------------------------------------------------------------------

        return {
            "company": company_name,
            "company_name": company_name,
            "ticker": resolved_symbol,

            "industry": overview_data.get(
                "industry"
            ),

            "sector": overview_data.get(
                "sector"
            ),

            "country": overview_data.get(
                "country"
            ),

            "exchange": overview_data.get(
                "exchange"
            ),

            "currency": overview_data.get(
                "currency"
            ),

            "description": overview_data.get(
                "description"
            ),

            "income_statement": income_statement,

            "balance_sheet": balance_sheet,

            "cash_flow_statement": cash_flow_statement,

            "statement_status": statement_status,

            "financial_metrics": {
                **market_data,
                **valuation_data,
            },

            "sources": [
                {
                    "provider": "yahoo_finance",
                    "type": "financial_market_data",
                }
            ],

            "source_records": source_records,

            "financial_observations": financial_observations,
        }

    # ========================================================================
    # Health Check
    # ========================================================================

    async def health_check(
        self,
    ) -> dict[str, bool]:
        """
        Check availability of configured financial sources.

        If YahooFinanceTool exposes health_check(), it is used.

        Otherwise Yahoo Finance is considered configured and
        available until an actual request fails.
        """

        result: dict[str, bool] = {
            "yahoo_finance": False,
        }

        try:
            health_check = getattr(
                self.yahoo_finance_tool,
                "health_check",
                None,
            )

            if callable(health_check):
                health_result = health_check()

                if inspect.isawaitable(
                    health_result
                ):
                    health_result = await health_result

                result["yahoo_finance"] = bool(
                    health_result
                )

            else:
                result["yahoo_finance"] = True

        except Exception:
            logger.exception(
                "Yahoo Finance health check failed."
            )

            result["yahoo_finance"] = False

        # --------------------------------------------------------------------
        # Registered Providers
        # --------------------------------------------------------------------

        for provider_name, provider in (
            self._providers.items()
        ):
            try:
                provider_health_check = getattr(
                    provider,
                    "health_check",
                    None,
                )

                if callable(
                    provider_health_check
                ):
                    health_result = (
                        provider_health_check()
                    )

                    if inspect.isawaitable(
                        health_result
                    ):
                        health_result = (
                            await health_result
                        )

                    result[provider_name] = bool(
                        health_result
                    )

                else:
                    result[provider_name] = True

            except Exception:
                logger.exception(
                    "Financial provider health check failed | "
                    "provider=%s",
                    provider_name,
                )

                result[provider_name] = False

        return result


# ============================================================================
# Public API
# ============================================================================

__all__ = [
    "FinancialProviderManager",
    "FinancialProviderError",
    "FinancialProviderNotFoundError",
]