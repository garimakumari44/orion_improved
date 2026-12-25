import pytest

from app.orchestration.capability import Capability
from app.orchestration.health_monitor import HealthMonitor
from app.orchestration.orchestration_service import OrchestrationService
from app.orchestration.tool_registry import ToolRegistry
from app.orchestration.tool_selector import ToolSelector
from tests.helpers.fake_tool import FakeTool


class BlockingPolicyEngine:
    def filter(self, tools, capability):
        return []


def test_policy_blocks_tool_selection():
    registry = ToolRegistry()
    registry.register(
        FakeTool(
            name="search_tool",
            capabilities=[Capability.WEB_SEARCH],
            healthy=True,
            enabled=True,
        )
    )

    service = OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=HealthMonitor(),
        policy_engine=BlockingPolicyEngine(),
    )

    with pytest.raises(PermissionError, match="rejected by policy"):
        service.select_tool(Capability.WEB_SEARCH)
