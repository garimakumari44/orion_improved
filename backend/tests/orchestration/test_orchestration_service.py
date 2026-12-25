import pytest

from app.orchestration.capability import Capability
from app.orchestration.health_monitor import HealthMonitor
from app.orchestration.orchestration_service import OrchestrationService
from app.orchestration.policies import PolicyEngine
from app.orchestration.tool_registry import ToolRegistry
from app.orchestration.tool_selector import ToolSelector
from tests.orchestration.conftest import FakeTool


@pytest.fixture
def search_tool():
    return FakeTool(
        name="search_tool",
        priority=10,
        capabilities=[Capability.WEB_SEARCH],
    )


@pytest.fixture
def registry(search_tool):
    result = ToolRegistry()
    result.register(search_tool)
    return result


@pytest.fixture
def health_monitor():
    return HealthMonitor()


@pytest.fixture
def policy_engine():
    return PolicyEngine()


@pytest.fixture
def service(registry, health_monitor, policy_engine):
    return OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=health_monitor,
        policy_engine=policy_engine,
    )


def test_select_tool_success(service):
    selected = service.select_tool(Capability.WEB_SEARCH)

    assert selected.name == "search_tool"


def test_select_tool_without_candidate():
    registry = ToolRegistry()
    service = OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=HealthMonitor(),
        policy_engine=PolicyEngine(),
    )

    with pytest.raises(ValueError, match="No tool supports capability"):
        service.select_tool(Capability.WEB_SEARCH)


def test_select_tool_rejects_unhealthy_candidates(
    registry,
    health_monitor,
    policy_engine,
):
    health_monitor = HealthMonitor(failure_threshold=1)
    health_monitor.record_failure("search_tool", "unavailable")

    service = OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=health_monitor,
        policy_engine=policy_engine,
    )

    with pytest.raises(RuntimeError, match="No healthy tools"):
        service.select_tool(Capability.WEB_SEARCH)


def test_select_tool_rejects_policy_blocked_candidates(
    registry,
    health_monitor,
):
    class BlockingPolicy:
        def filter(self, tools, capability):
            return []

    service = OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=health_monitor,
        policy_engine=BlockingPolicy(),
    )

    with pytest.raises(PermissionError, match="rejected by policy"):
        service.select_tool(Capability.WEB_SEARCH)


def test_select_tool_uses_highest_priority_candidate(
    registry,
    health_monitor,
    policy_engine,
):
    registry.register(
        FakeTool(
            name="lower_priority",
            priority=1,
            capabilities=[Capability.WEB_SEARCH],
        )
    )

    service = OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=health_monitor,
        policy_engine=policy_engine,
    )

    assert service.select_tool(Capability.WEB_SEARCH).name == "search_tool"
