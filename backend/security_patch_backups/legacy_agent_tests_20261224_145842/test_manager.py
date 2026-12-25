from types import SimpleNamespace

import pytest

from app.agents.base.agent_services import AgentServices
from app.agents.base.base_agent import BaseAgent
from app.agents.manager.agent_manager import AgentManager


def make_services():
    return AgentServices(
        llm=SimpleNamespace(),
        knowledge=SimpleNamespace(),
        retrieval=SimpleNamespace(),
        memory=SimpleNamespace(),
        tools=SimpleNamespace(),
        mcp=SimpleNamespace(),
        orchestration=SimpleNamespace(),
    )


class ManagerRegistryProbeAgent(BaseAgent):
    agent_id = "manager_registry_probe"
    category = "testing"
    description = "Agent manager metadata test."

    async def run(self, context):
        raise NotImplementedError


class ManagerSecondProbeAgent(BaseAgent):
    agent_id = "manager_second_probe"
    category = "testing"

    async def run(self, context):
        raise NotImplementedError


def test_manager_register_many_registers_agent_classes():
    manager = AgentManager(services=make_services())

    manager.register_many({
        "manager_registry_probe": ManagerRegistryProbeAgent,
        "manager_second_probe": ManagerSecondProbeAgent,
    })

    assert manager.has_agent("manager_registry_probe")
    assert manager.has_agent("manager_second_probe")


def test_manager_register_many_rejects_non_dictionary():
    manager = AgentManager(services=make_services())

    with pytest.raises(TypeError):
        manager.register_many([
            ("manager_registry_probe", ManagerRegistryProbeAgent)
        ])


def test_manager_register_many_none_is_safe():
    manager = AgentManager(services=make_services())

    assert manager.register_many(None) is None
    assert manager.list_agents() == []


def test_manager_has_agent_handles_invalid_names():
    manager = AgentManager(services=make_services())

    manager.register(
        "manager_registry_probe",
        ManagerRegistryProbeAgent,
        category="testing",
    )

    assert manager.has_agent("manager_registry_probe")
    assert manager.has_agent(" missing ") is False
    assert manager.has_agent(None) is False


def test_manager_get_agent_class_returns_registered_class():
    manager = AgentManager(services=make_services())

    manager.register(
        "manager_registry_probe",
        ManagerRegistryProbeAgent,
        category="testing",
    )

    assert (
        manager.get_agent_class("manager_registry_probe")
        is ManagerRegistryProbeAgent
    )


def test_manager_get_agent_injects_canonical_services():
    services = make_services()
    manager = AgentManager(services=services)

    manager.register(
        "manager_registry_probe",
        ManagerRegistryProbeAgent,
        category="testing",
    )

    agent = manager.get_agent("manager_registry_probe")

    assert isinstance(agent, ManagerRegistryProbeAgent)
    assert agent.services is services


def test_manager_get_agent_rejects_services_override():
    manager = AgentManager(services=make_services())

    manager.register(
        "manager_registry_probe",
        ManagerRegistryProbeAgent,
        category="testing",
    )

    with pytest.raises(TypeError, match="cannot be overridden"):
        manager.get_agent(
            "manager_registry_probe",
            services=make_services(),
        )


def test_manager_list_agents_returns_registered_names():
    manager = AgentManager(services=make_services())

    manager.register_many({
        "manager_registry_probe": ManagerRegistryProbeAgent,
        "manager_second_probe": ManagerSecondProbeAgent,
    })

    assert set(manager.list_agents()) == {
        "manager_registry_probe",
        "manager_second_probe",
    }


def test_manager_get_agent_info_returns_metadata():
    manager = AgentManager(services=make_services())

    manager.register(
        "manager_registry_probe",
        ManagerRegistryProbeAgent,
        category="testing",
        display_name="Manager Probe",
        description="Metadata contract test.",
        capabilities=["manager.probe"],
        dependencies=["knowledge"],
    )

    info = manager.get_agent_info("manager_registry_probe")

    assert info["agent_id"] == "manager_registry_probe"
    assert info["agent_name"] == "manager_registry_probe"
    assert info["name"] == "Manager Probe"
    assert info["category"] == "testing"
    assert info["description"] == "Metadata contract test."
    assert info["capabilities"] == ["manager.probe"]
    assert info["dependencies"] == ["knowledge"]


def test_manager_list_agent_info_returns_all_registered_metadata():
    manager = AgentManager(services=make_services())

    manager.register_many({
        "manager_registry_probe": ManagerRegistryProbeAgent,
        "manager_second_probe": ManagerSecondProbeAgent,
    })

    info = manager.list_agent_info()

    names = {item["agent_id"] for item in info}

    assert names == {
        "manager_registry_probe",
        "manager_second_probe",
    }