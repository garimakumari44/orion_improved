from types import SimpleNamespace

import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult, AgentStatus
from app.agents.base.agent_services import AgentServices
from app.agents.base.registry import AgentRegistry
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


class ManagerProbeAgent(BaseAgent):
    agent_id = "manager_probe"

    def __init__(self, services):
        super().__init__(services=services)
        self.received_context = None

    async def run(self, context):
        self.received_context = context
        return AgentResult.success(
            agent_name=self.agent_id,
            data={"ok": True},
            task_id=context.task_id,
        )


def test_manager_reuses_supplied_registry_instance():
    services = make_services()
    registry = AgentRegistry()

    manager = AgentManager(
        services=services,
        registry=registry,
    )

    assert manager.registry is registry


def test_manager_rejects_missing_services():
    with pytest.raises(ValueError, match="AgentServices is required"):
        AgentManager(services=None)


def test_manager_rejects_invalid_services_type():
    with pytest.raises(TypeError, match="AgentServices"):
        AgentManager(services=object())


def test_manager_requires_existing_agent_context():
    manager = AgentManager(services=make_services())

    with pytest.raises(ValueError, match="AgentContext"):
        manager._require_context(None)

    with pytest.raises(TypeError, match="AgentContext"):
        manager._require_context({"task_id": "invalid"})


@pytest.mark.asyncio
async def test_manager_executes_registered_agent_with_same_context():
    services = make_services()
    registry = AgentRegistry()
    manager = AgentManager(services=services, registry=registry)

    manager.register(
        "manager_probe",
        ManagerProbeAgent,
        category="testing",
        capabilities=["manager.probe"],
    )

    context = AgentContext(
        query="manager test",
        task_id="manager-task-1",
        task_type="testing",
        services=services,
    )

    result = await manager.execute("manager_probe", context)

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.COMPLETED
    assert context.get_result("manager_probe") is result
    assert context.services is services


@pytest.mark.asyncio
async def test_manager_rejects_unregistered_agent():
    services = make_services()
    manager = AgentManager(services=services)

    context = AgentContext(
        query="manager test",
        task_id="manager-task-2",
        task_type="testing",
        services=services,
    )

    with pytest.raises(ValueError, match="not registered"):
        await manager.execute("missing_agent", context)


@pytest.mark.asyncio
async def test_manager_rejects_invalid_agent_kwargs():
    services = make_services()
    manager = AgentManager(services=services)

    context = AgentContext(
        query="manager test",
        task_id="manager-task-3",
        task_type="testing",
        services=services,
    )

    with pytest.raises(TypeError):
        await manager.execute(
            "missing_agent",
            context,
            agent_kwargs=[],
        )