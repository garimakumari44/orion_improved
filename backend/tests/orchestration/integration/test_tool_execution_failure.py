import pytest

from app.orchestration.capability import Capability
from app.orchestration.health_monitor import HealthMonitor
from app.orchestration.orchestration_service import OrchestrationService
from app.orchestration.policies import PolicyEngine
from app.orchestration.tool_executor import ToolExecutor
from app.orchestration.tool_registry import ToolRegistry
from app.orchestration.tool_selector import ToolSelector
from tests.helpers.fake_tool import FakeTool


@pytest.mark.asyncio
async def test_tool_execution_failure():
    registry = ToolRegistry()

    failing_tool = FakeTool(
        name="failing_tool",
        should_fail=True,
        capabilities=[Capability.WEB_SEARCH],
    )
    registry.register(failing_tool)

    service = OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=HealthMonitor(),
        policy_engine=PolicyEngine(),
    )

    selected = service.select_tool(Capability.WEB_SEARCH)

    result = await ToolExecutor(max_retries=0).execute(
        selected,
        query="OpenAI",
    )

    assert result.success is False
    assert result.tool_name == "failing_tool"
    assert result.data is None
    assert result.error == "Tool failed"
    assert result.latency >= 0
