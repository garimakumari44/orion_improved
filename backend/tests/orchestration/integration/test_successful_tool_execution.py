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
async def test_successful_tool_execution():
    registry = ToolRegistry()

    tool = FakeTool(
        name="search_tool",
        priority=10,
        enabled=True,
        healthy=True,
        capabilities=[Capability.WEB_SEARCH],
    )

    registry.register(tool)

    service = OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=HealthMonitor(),
        policy_engine=PolicyEngine(),
    )

    selected = service.select_tool(Capability.WEB_SEARCH)

    result = await ToolExecutor().execute(
        selected,
        query="OpenAI",
    )

    assert selected.name == "search_tool"
    assert result.success is True
    assert result.tool_name == "search_tool"
    assert result.data == {"message": "success"}
    assert result.error is None
    assert result.latency >= 0
