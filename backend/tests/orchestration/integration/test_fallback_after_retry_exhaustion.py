import pytest

from app.orchestration.capability import Capability
from app.orchestration.fallback_manager import FallbackManager
from app.orchestration.health_monitor import HealthMonitor
from app.orchestration.orchestration_service import OrchestrationService
from app.orchestration.policies import PolicyEngine
from app.orchestration.retry_manager import RetryManager
from app.orchestration.tool_executor import ToolExecutor
from app.orchestration.tool_selector import ToolSelector
from tests.helpers.fake_tool import FakeTool


@pytest.mark.asyncio
async def test_fallback_after_retry_exhaustion(tool_registry):
    primary = FakeTool(
        name="primary",
        priority=10,
        should_fail=True,
        capabilities=[Capability.WEB_SEARCH],
    )

    fallback = FakeTool(
        name="fallback",
        priority=5,
        should_fail=False,
        capabilities=[Capability.WEB_SEARCH],
    )

    tool_registry.register(primary)
    tool_registry.register(fallback)

    service = OrchestrationService(
        registry=tool_registry,
        selector=ToolSelector(tool_registry),
        health_monitor=HealthMonitor(),
        policy_engine=PolicyEngine(),
    )

    executor = ToolExecutor(max_retries=0)
    retry_manager = RetryManager(
        max_retries=1,
        initial_delay=0,
    )

    fallback_manager = FallbackManager(tool_registry)
    fallback_manager.register("primary", ["fallback"])

    selected = service.select_tool(Capability.WEB_SEARCH)
    assert selected.name == "primary"

    retry_result = await retry_manager.run(
        executor.execute,
        selected,
    )

    assert retry_result.success is False
    assert retry_result.attempts == 2
    assert retry_result.output.success is False
    assert retry_result.output.tool_name == "primary"

    fallback_tool = fallback_manager.get_next_tool(
        failed_tool="primary",
        attempted_tools=["primary"],
        capability=Capability.WEB_SEARCH,
    )

    assert fallback_tool is not None
    assert fallback_tool.name == "fallback"

    final_result = await executor.execute(fallback_tool)

    assert final_result.success is True
    assert final_result.tool_name == "fallback"
    assert final_result.data == {"message": "success"}
