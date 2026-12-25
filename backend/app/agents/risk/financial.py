from __future__ import annotations

import logging
import math
from typing import Any


logger = logging.getLogger(__name__)


class FinancialRiskAnalyzer:
    """
    Detect financial risks from explicitly supplied, precomputed metrics.

    This analyzer does not derive ratios from raw financial statements.
    """

    name = "financial_risk"

    @staticmethod
    def _valid_number(value: Any) -> bool:
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        )

    async def analyze(
        self,
        company: dict[str, Any],
    ) -> list[dict[str, Any]]:
        risks: list[dict[str, Any]] = []

        financials = company.get("financials")
        if not isinstance(financials, dict):
            return risks

        debt_ratio = financials.get("debt_ratio")
        if self._valid_number(debt_ratio) and debt_ratio > 0.6:
            risks.append({
                "type": "debt_risk",
                "description": "High leverage may impact financial flexibility",
                "severity": 4,
                "metric": debt_ratio,
            })

        cashflow = financials.get("free_cash_flow")
        if self._valid_number(cashflow) and cashflow < 0:
            risks.append({
                "type": "cashflow_risk",
                "description": "Negative free cash flow",
                "severity": 3,
                "metric": cashflow,
            })

        margin = financials.get("operating_margin")
        if self._valid_number(margin) and margin < 0.1:
            risks.append({
                "type": "margin_risk",
                "description": "Low operating margins indicate profitability pressure",
                "severity": 2,
                "metric": margin,
            })

        return risks
