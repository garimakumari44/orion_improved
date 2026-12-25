import pytest

from app.services.planner_service import PlannerService


def test_planner_service_requires_llm_manager():
    with pytest.raises(
        ValueError,
        match="requires an LLMManager",
    ):
        PlannerService(llm_manager=None)
