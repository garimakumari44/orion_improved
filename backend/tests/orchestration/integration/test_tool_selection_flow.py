from __future__ import annotations

import pytest

from app.orchestration.capability import Capability
from app.orchestration.health_monitor import HealthMonitor
from app.orchestration.orchestration_service import OrchestrationService
from app.orchestration.policies import PolicyEngine
from app.orchestration.tool_executor import ToolExecutor
from app.orchestration.tool_registry import ToolRegistry
from app.orchestration.tool_selector import ToolSelector
from tests.orchestration.conftest import FakeTool


@pytest.fixture
def registry():
    result = ToolRegistry()
    result.register(
        FakeTool(
            name="search",
            priority=10,
            capabilities=[Capability.WEB_SEARCH],
        )
    )
    result.register(
        FakeTool(
            name="calculator",
            priority=5,
            capabilities=[Capability.DATA_ANALYSIS],
        )
    )
    result.register(
        FakeTool(
            name="weather",
            priority=5,
            capabilities=[Capability.WEB_BROWSE],
        )
    )
    return result


@pytest.fixture
def service(registry):
    return OrchestrationService(
        registry=registry,
        selector=ToolSelector(registry),
        health_monitor=HealthMonitor(),
        policy_engine=PolicyEngine(),
    )


@pytest.mark.asyncio
async def test_select_search_tool(service):
    tool = service.select_tool(Capability.WEB_SEARCH)
    result = await ToolExecutor().execute(
        tool,
        query="latest AI news",
    )

    assert result.success is True
    assert result.tool_name == "search"


@pytest.mark.asyncio
async def test_select_calculator_capability(service):
    tool = service.select_tool(Capability.DATA_ANALYSIS)
    result = await ToolExecutor().execute(
        tool,
        query="2 + 2",
    )

    assert result.success is True
    assert result.tool_name == "calculator"


@pytest.mark.asyncio
async def test_select_weather_capability(service):
    tool = service.select_tool(Capability.WEB_BROWSE)
    result = await ToolExecutor().execute(
        tool,
        query="weather in Delhi",
    )

    assert result.success is True
    assert result.tool_name == "weather"


def test_registry_contains_all_registered_tools(registry):
    tools = registry.all_tools()
    registered = tools["local"] + tools["mcp"]
    names = {tool.name for tool in registered}

    assert len(registered) == 3
    assert {"search", "calculator", "weather"} <= names


@pytest.mark.asyncio
async def test_every_registered_tool_can_execute(registry):
    tools = registry.all_tools()
    registered = tools["local"] + tools["mcp"]

    for tool in registered:
        result = await ToolExecutor().execute(tool, query="test")
        assert result.success is True
        assert result.tool_name == tool.name


def test_selector_returns_registered_tool(service, registry):
    tool = service.select_tool(Capability.WEB_SEARCH)
    names = set(registry.tool_names())

    assert tool.name in names


def test_selection_is_repeatable(service):
    first = service.select_tool(Capability.WEB_SEARCH)
    second = service.select_tool(Capability.WEB_SEARCH)

    assert first.name == second.name


@pytest.mark.asyncio
async def test_executor_receives_selected_tool(service):
    tool = service.select_tool(Capability.WEB_SEARCH)
    result = await ToolExecutor().execute(
        tool,
        query="search GitHub",
    )

    assert result.tool_name == tool.name
    assert result.success is True
