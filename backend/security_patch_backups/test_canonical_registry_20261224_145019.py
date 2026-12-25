import pytest

from app.agents.base.registry import AgentRegistry
from app.agents.base.base_agent import BaseAgent
from app.agents.registry_loader import register_agents


class ProbeAgent(BaseAgent):
    agent_id = "probe"

    async def run(self, context):
        raise NotImplementedError


class SecondProbeAgent(BaseAgent):
    agent_id = "second_probe"

    async def run(self, context):
        raise NotImplementedError


def make_registry():
    return AgentRegistry()


def test_registry_registers_agent_class_without_instantiating():
    registry = make_registry()

    registry.register(
        agent_name="probe",
        agent_class=ProbeAgent,
        category="testing",
        capabilities=["probe.execute"],
    )

    assert registry.exists("probe")
    assert registry.get_class("probe") is ProbeAgent


def test_registry_rejects_duplicate_agent_name():
    registry = make_registry()

    registry.register(
        agent_name="probe",
        agent_class=ProbeAgent,
        category="testing",
        capabilities=["probe.execute"],
    )

    with pytest.raises(ValueError):
        registry.register(
            agent_name="probe",
            agent_class=SecondProbeAgent,
            category="testing",
            capabilities=["probe.second"],
        )

    assert registry.get_class("probe") is ProbeAgent
    assert not registry.exists("second_probe")


def test_registry_rejects_duplicate_capability_ownership():
    registry = make_registry()

    registry.register(
        agent_name="probe",
        agent_class=ProbeAgent,
        category="testing",
        capabilities=["shared.capability"],
    )

    with pytest.raises(ValueError):
        registry.register(
            agent_name="second_probe",
            agent_class=SecondProbeAgent,
            category="testing",
            capabilities=["shared.capability"],
        )

    assert registry.exists("probe")
    assert not registry.exists("second_probe")


def test_registry_capability_lookup_and_enabled_filtering():
    registry = make_registry()

    registry.register(
        agent_name="probe",
        agent_class=ProbeAgent,
        category="testing",
        capabilities=["probe.execute"],
        enabled=True,
    )

    registry.register(
        agent_name="second_probe",
        agent_class=SecondProbeAgent,
        category="testing",
        capabilities=["probe.disabled"],
        enabled=False,
    )

    assert registry.capability_exists("probe.execute")
    assert not registry.capability_exists("unknown.capability")

    enabled = registry.get_enabled_by_capability("probe.execute")
    assert len(enabled) == 1
    assert enabled[0].agent_id == "probe"

    disabled = registry.get_enabled_by_capability("probe.disabled")
    assert disabled == []


def test_registry_validation_and_description():
    registry = make_registry()

    registry.register(
        agent_name="probe",
        agent_class=ProbeAgent,
        category="testing",
        display_name="Probe Agent",
        description="Registry contract test agent.",
        capabilities=["probe.execute"],
    )

    assert registry.validate() is True

    description = registry.describe()

    assert isinstance(description, dict)
    assert "probe" in description


def test_registry_clear_removes_agents_and_capabilities():
    registry = make_registry()

    registry.register(
        agent_name="probe",
        agent_class=ProbeAgent,
        category="testing",
        capabilities=["probe.execute"],
    )

    registry.clear()

    assert not registry.exists("probe")
    assert not registry.capability_exists("probe.execute")
    assert registry.list_agent_names() == []


def test_production_registry_loader_returns_populated_registry():
    registry = AgentRegistry()

    returned = register_agents(registry)

    assert returned is registry
    assert returned.validate() is True

    expected_agents = {
        "planner",
        "company",
        "financial",
        "industry",
        "macro",
        "news",
        "risk",
        "valuation",
        "evidence",
        "critic",
        "investment_committee",
    }

    assert expected_agents.issubset(set(returned.list_agent_names()))

    required_capabilities = {
        "company.research",
        "financial.analysis",
        "industry.analysis",
        "macro.analysis",
        "news.research",
        "risk.analysis",
        "valuation.analysis",
        "evidence.verify",
        "research.critique",
        "investment.decision",
    }

    registered_capabilities = set(returned.list_capabilities())

    assert required_capabilities.issubset(registered_capabilities)