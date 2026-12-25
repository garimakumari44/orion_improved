import pytest

from app.orchestration.capability import Capability
from app.orchestration.health_monitor import HealthMonitor
from app.orchestration.orchestration_service import OrchestrationService
from app.orchestration.policies import PolicyEngine
from app.orchestration.tool_executor import ToolExecutor
from app.orchestration.tool_registry import ToolRegistry
from app.orchestration.tool_selector import ToolSelector
from tests.orchestration.conftest import FakeTool


@pytest.mark.asyncio
async def test_unhealthy_primary_is_skipped_and_backup_executes():
    registry = ToolRegistry()

    primary = FakeTool(
        name="primary_tool",
        priority=10,
        capabilities=[Capability.WEB_SEARCH],
    )
    backup = FakeTool(
        name="backup_tool",
        priority=5,
        capabilities=[Capability.WEB_SEARCH],
    )

    registry.register(primary)
    registry.register(backup)

    health_monitor = HealthMonitor(failure_threshold=3)

    health_monitor.register_tool("primary_tool")
    health_monitor.register_tool("backup_tool")

    for _ in range(3):
        health_monitor.record_failure("primary_tool", "error")

    service = OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=health_monitor,
        policy_engine=PolicyEngine(),
    )

    selected = service.select_tool(Capability.WEB_SEARCH)
    result = await ToolExecutor().execute(selected)

    assert selected.name == "backup_tool"
    assert result.success is True
    assert result.data == {"message": "success"}

    assert health_monitor.is_healthy("primary_tool") is False
    assert health_monitor.is_healthy("backup_tool") is True
