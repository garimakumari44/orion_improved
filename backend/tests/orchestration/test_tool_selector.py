import pytest

from app.orchestration.capability import Capability
from app.orchestration.tool_selector import (
    ToolSelector,
    ToolSelectionError,
)
from tests.orchestration.conftest import FakeTool


def test_select_best_priority(tool_registry):
    tool_registry.register(
        FakeTool(name="low", priority=1)
    )
    tool_registry.register(
        FakeTool(name="high", priority=10)
    )

    selected = ToolSelector(tool_registry).select(
        Capability.WEB_SEARCH
    )

    assert selected.name == "high"


def test_selector_ignores_disabled_tools(tool_registry):
    tool_registry.register(
        FakeTool(name="disabled", enabled=False)
    )

    with pytest.raises(ToolSelectionError):
        ToolSelector(tool_registry).select(
            Capability.WEB_SEARCH
        )


def test_selector_does_not_own_runtime_health_filtering(tool_registry):
    unhealthy = FakeTool(
        name="unhealthy_but_enabled",
        healthy=False,
        enabled=True,
    )
    tool_registry.register(unhealthy)

    # Runtime health filtering belongs to OrchestrationService.
    selected = ToolSelector(tool_registry).select(
        Capability.WEB_SEARCH
    )

    assert selected.name == "unhealthy_but_enabled"


def test_no_capability():
    from app.orchestration.tool_registry import ToolRegistry

    selector = ToolSelector(ToolRegistry())

    with pytest.raises(ToolSelectionError):
        selector.select(Capability.WEB_SEARCH)
