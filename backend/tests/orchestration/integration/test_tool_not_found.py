import pytest

from app.orchestration.capability import Capability
from app.orchestration.health_monitor import HealthMonitor
from app.orchestration.orchestration_service import OrchestrationService
from app.orchestration.policies import PolicyEngine
from app.orchestration.tool_registry import ToolRegistry
from app.orchestration.tool_selector import ToolSelector


def test_tool_not_found(tool_registry):
    service = OrchestrationService(
        registry=tool_registry,
        selector=ToolSelector(tool_registry),
        health_monitor=HealthMonitor(),
        policy_engine=PolicyEngine(),
    )

    with pytest.raises(ValueError, match="No tool supports"):
        service.select_tool(Capability.WEB_SEARCH)
