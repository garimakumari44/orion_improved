
from __future__ import annotations

import math
from typing import List

from .models import ComparableCompany


class ComparableAnalysis:
    """
    Peer comparison statistics.

    Calculates average valuation multiples from supplied
    comparable-company records.

    This class does not estimate the target company's value.
    """

    def __init__(
        self,
        companies: List[ComparableCompany],
    ) -> None:

        if not isinstance(companies, list):
            raise TypeError(
                "companies must be a list."
            )

        self.companies = companies

    def average_multiple(
        self,
        metric: str,
    ) -> float:
        """
        Calculate the arithmetic mean of a peer valuation multiple.

        Missing values (None) are excluded.

        Zero is retained as a legitimate numeric observation.

        Invalid values such as booleans, NaN, infinity, and
        non-numeric values raise an exception.
        """

        if not isinstance(metric, str) or not metric.strip():
            raise ValueError(
                "metric must be a non-empty string."
            )

        values = []

        for company in self.companies:

            value = getattr(
                company,
                metric,
                None,
            )

            if value is None:
                continue

            if isinstance(value, bool):
                raise TypeError(
                    f"{metric} must be numeric, not bool."
                )

            try:
                numeric_value = float(value)

            except (TypeError, ValueError, OverflowError) as exc:
                raise TypeError(
                    f"{metric} must contain numeric values."
                ) from exc

            if not math.isfinite(numeric_value):
                raise ValueError(
                    f"{metric} must contain only finite values."
                )

            values.append(numeric_value)

        if not values:
            return 0.0

        try:
            average = math.fsum(values) / len(values)

        except (OverflowError, ValueError) as exc:
            raise ValueError(
                f"Unable to calculate average for {metric}."
            ) from exc

        if not math.isfinite(average):
            raise ValueError(
                f"Average {metric} is non-finite."
            )

        return average

    def valuation_summary(self) -> dict:
        """
        Return descriptive peer multiple statistics.

        These values are peer averages, not target-company
        valuation estimates.
        """

        return {
            "average_pe": self.average_multiple("pe_ratio"),
            "average_ev_revenue": self.average_multiple("ev_revenue"),
            "average_ev_ebitda": self.average_multiple("ev_ebitda"),
            "peer_count": len(self.companies),
        }
