import pytest

from app.agents.base.base_agent import BaseAgent
from app.agents.base.registry import AgentRegistry


class RegistryProbeAgent(BaseAgent):
    agent_id = "registry_probe"

    async def run(self, context):
        raise NotImplementedError


class RegistrySecondProbeAgent(BaseAgent):
    agent_id = "registry_second_probe"

    async def run(self, context):
        raise NotImplementedError


def registration(name, agent_class, category, capabilities):
    return {
        "agent_name": name,
        "agent_class": agent_class,
        "category": category,
        "capabilities": capabilities,
    }


def test_register_many_registers_multiple_agent_classes():
    registry = AgentRegistry()

    registry.register_many([
        registration(
            "registry_probe",
            RegistryProbeAgent,
            "testing",
            ["probe.execute"],
        ),
        registration(
            "registry_second_probe",
            RegistrySecondProbeAgent,
            "testing",
            ["probe.inspect"],
        ),
    ])

    assert registry.list_agent_names() == [
        "registry_probe",
        "registry_second_probe",
    ]


def test_register_many_rejects_invalid_configuration():
    registry = AgentRegistry()

    with pytest.raises(TypeError):
        registry.register_many([
            registration(
                "registry_probe",
                RegistryProbeAgent,
                "testing",
                ["probe.execute"],
            ),
            "invalid-entry",
        ])

    assert registry.exists("registry_probe")


def test_register_many_none_is_safe():
    registry = AgentRegistry()

    assert registry.register_many(None) is None
    assert registry.list_agent_names() == []


def test_registry_resolves_agent_by_name():
    registry = AgentRegistry()

    registry.register(
        **registration(
            "registry_probe",
            RegistryProbeAgent,
            "testing",
            ["probe.execute"],
        )
    )

    metadata = registry.resolve(agent_name="registry_probe")

    assert metadata.agent_id == "registry_probe"
    assert metadata.agent_class is RegistryProbeAgent


def test_registry_resolves_agent_by_capability():
    registry = AgentRegistry()

    registry.register(
        **registration(
            "registry_probe",
            RegistryProbeAgent,
            "testing",
            ["probe.execute"],
        )
    )

    metadata = registry.resolve(capability="probe.execute")

    assert metadata.agent_id == "registry_probe"
    assert registry.get_agent_name_for_capability(
        "probe.execute"
    ) == "registry_probe"

    resolution = registry.resolve_capability("probe.execute")

    assert resolution == {
        "capability": "probe.execute",
        "agent_name": "registry_probe",
    }


def test_registry_rejects_ambiguous_resolution():
    registry = AgentRegistry()

    with pytest.raises(ValueError):
        registry.resolve()

    with pytest.raises(ValueError):
        registry.resolve(
            agent_name="registry_probe",
            capability="probe.execute",
        )


def test_registry_category_and_capability_queries():
    registry = AgentRegistry()

    registry.register(
        **registration(
            "registry_probe",
            RegistryProbeAgent,
            "testing",
            ["probe.execute"],
        )
    )

    registry.register(
        **registration(
            "registry_second_probe",
            RegistrySecondProbeAgent,
            "analysis",
            ["probe.inspect"],
        )
    )

    testing_agents = registry.get_by_category("testing")
    capability_agents = registry.get_by_capability("probe.execute")

    assert [item.agent_id for item in testing_agents] == [
        "registry_probe"
    ]

    assert [item.agent_id for item in capability_agents] == [
        "registry_probe"
    ]

    assert registry.get_by_category("missing") == []
    assert registry.get_by_capability("missing") == []


def test_registry_enabled_category_filtering():
    registry = AgentRegistry()

    registry.register(
        **registration(
            "registry_probe",
            RegistryProbeAgent,
            "testing",
            ["probe.execute"],
        ),
        enabled=True,
    )

    registry.register(
        **registration(
            "registry_second_probe",
            RegistrySecondProbeAgent,
            "testing",
            ["probe.inspect"],
        ),
        enabled=False,
    )

    assert registry.is_enabled("registry_probe")
    assert not registry.is_enabled("registry_second_probe")

    enabled = registry.get_enabled_by_category("testing")

    assert [item.agent_id for item in enabled] == [
        "registry_probe"
    ]


def test_registry_rejects_unknown_capability_resolution():
    registry = AgentRegistry()

    with pytest.raises(KeyError):
        registry.get_agent_name_for_capability("unknown.capability")