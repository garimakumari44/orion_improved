import pytest

from app.orchestration.capability import Capability
from app.orchestration.health_monitor import HealthMonitor
from app.orchestration.orchestration_service import OrchestrationService
from app.orchestration.policies import PolicyEngine
from app.orchestration.tool_executor import ToolExecutor
from app.orchestration.tool_selector import ToolSelector


@pytest.mark.asyncio
async def test_successful_tool_execution(tool_registry, fake_tool):
    tool_registry.register(fake_tool)

    service = OrchestrationService(
        registry=tool_registry,
        selector=ToolSelector(tool_registry),
        health_monitor=HealthMonitor(),
        policy_engine=PolicyEngine(),
    )

    # Selection and execution are separate responsibilities.
    selected_tool = service.select_tool(Capability.WEB_SEARCH)
    result = await ToolExecutor().execute(selected_tool)

    assert result.success is True
    assert result.tool_name == fake_tool.name
    assert result.data == {"message": "success"}
    assert result.error is None
    assert result.latency >= 0
