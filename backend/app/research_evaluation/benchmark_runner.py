"""Reproducible offline regression benchmark, not a real-world accuracy study."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from app.agents.critic.verification import VerificationEngine

DATASET = Path(__file__).parent / "datasets" / "passage_cases.json"
LABELS = ("verified", "needs_review", "unsupported", "conflicting")


def legacy_verdict(evidence: list[dict[str, Any]]) -> str:
    """Reproduce v1's source+passage+producer-label policy on these fixtures."""
    usable = [e for e in evidence if e.get("source") or e.get("url")]
    usable = [e for e in usable if e.get("passage")]
    if not usable:
        return "unsupported"
    labels = {e.get("support_status") for e in usable}
    if labels & {"contradicted", "conflicting", "refuted"}:
        return "conflicting"
    if labels & {"supported", "entails", "entailed", "verified"}:
        return "verified"
    return "needs_review"


def metrics(rows: list[dict], key: str) -> dict:
    total = len(rows)
    actual = sum(row[key] == "verified" for row in rows)
    true = sum(row["expected"] == row[key] == "verified" for row in rows)
    expected = sum(row["expected"] == "verified" for row in rows)
    conflicts = sum(row["expected"] == "conflicting" for row in rows)
    return {
        "correct": sum(row[key] == row["expected"] for row in rows),
        "total": total,
        "false_accepts": actual - true,
        "support_precision": true / actual if actual else None,
        "support_recall": true / expected if expected else None,
        "conflict_recall": sum(row[key] == row["expected"] == "conflicting" for row in rows) / conflicts if conflicts else None,
        "needs_review": sum(row[key] == "needs_review" for row in rows),
    }


async def run_benchmark() -> dict:
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    engine = VerificationEngine()
    rows = []
    for case in cases:
        result = await engine.verify([{"text": case["claim"], "evidence": case["evidence"]}])
        verdict = result["results"][0]
        rows.append({
            "id": case["id"], "claim": case["claim"], "expected": case["expected"],
            "baseline": legacy_verdict(case["evidence"]), "current": verdict["status"],
            "reason": verdict["reason"],
        })
    return {
        "dataset": "passage-fixtures-v1", "scope": "Synthetic passage-verification regression cases; not live research accuracy.",
        "baseline_version": "reliability-v1 policy", "current_version": "passage-v2",
        "baseline": metrics(rows, "baseline"), "current": metrics(rows, "current"), "cases": rows,
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_benchmark()), indent=2))
