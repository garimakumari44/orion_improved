
from types import SimpleNamespace

import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult, AgentStatus
from app.agents.base.agent_services import AgentServices
from app.agents.base.base_agent import BaseAgent
from app.agents.manager.agent_manager import AgentManager


def make_services():
    """Create lightweight canonical application services."""
    return AgentServices(
        llm=SimpleNamespace(),
        knowledge=SimpleNamespace(),
        retrieval=SimpleNamespace(),
        memory=SimpleNamespace(),
        tools=SimpleNamespace(),
        mcp=SimpleNamespace(),
        orchestration=SimpleNamespace(),
    )


class FakeRegistry:
    """Minimal registry implementing the AgentManager contract."""

    def __init__(self):
        self.agents = {}

    def exists(self, name):
        return name in self.agents

    def register(self, agent_name, agent_class, **metadata):
        if agent_name in self.agents:
            raise ValueError(f"Agent '{agent_name}' already registered.")
        self.agents[agent_name] = agent_class

    def get_class(self, name):
        return self.agents[name]


class TrackingAgent(BaseAgent):
    agent_id = "tracking"

    def __init__(self, services):
        super().__init__(services=services)
        self.received_context = None
        self.initialize_count = 0
        self.validation_count = 0
        self.cleanup_count = 0
        self.run_count = 0

    async def initialize(self):
        self.initialize_count += 1
        await super().initialize()

    async def validate_task(self, context):
        self.validation_count += 1
        return await super().validate_task(context)

    async def cleanup(self):
        self.cleanup_count += 1

    async def run(self, context):
        self.run_count += 1
        self.received_context = context

        return AgentResult.success(
            agent_name=self.agent_id,
            data={"executed": True},
            task_id=context.task_id,
        )


class FailingAgent(TrackingAgent):
    agent_id = "failing"

    async def run(self, context):
        self.run_count += 1
        self.received_context = context
        raise RuntimeError("intentional test failure")


class CleanupFailingAgent(TrackingAgent):
    agent_id = "cleanup_failing"

    async def cleanup(self):
        self.cleanup_count += 1
        raise RuntimeError("cleanup failed")


class InvalidResultAgent(TrackingAgent):
    agent_id = "invalid_result"

    async def run(self, context):
        return {"status": "success"}


def make_context(services, task_id="task-001"):
    return AgentContext(
        query="Test agent execution",
        task_id=task_id,
        task_type="testing",
        services=services,
    )


def make_manager(services):
    return AgentManager(
        services=services,
        registry=FakeRegistry(),
    )


@pytest.mark.asyncio
async def test_manager_execute_preserves_context_identity():
    services = make_services()
    context = make_context(services)

    manager = make_manager(services)
    manager.register("tracking", TrackingAgent)

    result = await manager.execute("tracking", context)

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.COMPLETED

    agent_context_result = context.get_result("tracking")
    assert agent_context_result is result

    # Verify that the specialized agent received the exact context.
    # The instance is available through a direct construction test below.


@pytest.mark.asyncio
async def test_execute_agent_preserves_exact_context():
    services = make_services()
    context = make_context(services)

    manager = make_manager(services)
    agent = TrackingAgent(services=services)

    result = await manager.execute_agent(
        agent,
        context,
        agent_name="tracking",
    )

    assert isinstance(result, AgentResult)
    assert agent.received_context is context
    assert agent.received_context is not AgentContext(
        query=context.query,
        task_id=context.task_id,
        task_type=context.task_type,
        services=services,
    )


@pytest.mark.asyncio
async def test_manager_injects_canonical_services():
    services = make_services()
    context = make_context(services)

    manager = make_manager(services)
    manager.register("tracking", TrackingAgent)

    agent = manager.get_agent("tracking")

    assert agent.services is services
    assert agent.llm is services.llm
    assert agent.knowledge is services.knowledge
    assert agent.retrieval is services.retrieval


@pytest.mark.asyncio
async def test_base_agent_owns_lifecycle_exactly_once():
    services = make_services()
    context = make_context(services)

    manager = make_manager(services)
    agent = TrackingAgent(services=services)

    result = await manager.execute_agent(
        agent,
        context,
        agent_name="tracking",
    )

    assert result.status == AgentStatus.COMPLETED
    assert agent.initialize_count == 1
    assert agent.validation_count == 1
    assert agent.run_count == 1
    assert agent.cleanup_count == 1


@pytest.mark.asyncio
async def test_successful_result_is_registered_exactly_once(monkeypatch):
    services = make_services()
    context = make_context(services)

    manager = make_manager(services)
    agent = TrackingAgent(services=services)

    original_add_result = context.add_result
    registered_results = []

    def tracked_add_result(result):
        registered_results.append(result)
        original_add_result(result)

    monkeypatch.setattr(context, "add_result", tracked_add_result)

    result = await manager.execute_agent(
        agent,
        context,
        agent_name="tracking",
    )

    assert result.status == AgentStatus.COMPLETED
    assert len(registered_results) == 1
    assert registered_results[0] is result
    assert context.get_result("tracking") is result


@pytest.mark.asyncio
async def test_execution_failure_returns_registered_failure_result(
    monkeypatch,
):
    services = make_services()
    context = make_context(services)

    manager = make_manager(services)
    agent = FailingAgent(services=services)

    original_add_result = context.add_result
    registered_results = []

    def tracked_add_result(result):
        registered_results.append(result)
        original_add_result(result)

    monkeypatch.setattr(context, "add_result", tracked_add_result)

    result = await manager.execute_agent(
        agent,
        context,
        agent_name="failing",
    )

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.FAILED
    assert result.agent_name == "failing"
    assert "intentional test failure" in result.error

    assert len(registered_results) == 1
    assert registered_results[0] is result
    assert context.get_result("failing") is result

    assert agent.initialize_count == 1
    assert agent.validation_count == 1
    assert agent.run_count == 1
    assert agent.cleanup_count == 1


@pytest.mark.asyncio
async def test_cleanup_failure_does_not_replace_success_result():
    services = make_services()
    context = make_context(services)

    manager = make_manager(services)
    agent = CleanupFailingAgent(services=services)

    result = await manager.execute_agent(
        agent,
        context,
        agent_name="cleanup_failing",
    )

    assert result.status == AgentStatus.COMPLETED
    assert context.get_result("cleanup_failing") is result
    assert agent.cleanup_count == 1


@pytest.mark.asyncio
async def test_manager_rejects_non_agent_result():
    services = make_services()
    context = make_context(services)

    manager = make_manager(services)
    agent = InvalidResultAgent(services=services)

    # BaseAgent catches invalid run() output and converts it into
    # a canonical failure AgentResult.
    result = await manager.execute_agent(
        agent,
        context,
        agent_name="invalid_result",
    )

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.FAILED
    assert "AgentResult" in result.error


@pytest.mark.asyncio
async def test_manager_rejects_wrong_context_type():
    services = make_services()
    manager = make_manager(services)
    agent = TrackingAgent(services=services)

    with pytest.raises(TypeError, match="AgentContext"):
        await manager.execute_agent(
            agent,
            {"task_id": "invalid"},
        )


def test_manager_rejects_services_override():
    services = make_services()
    manager = make_manager(services)
    manager.register("tracking", TrackingAgent)

    with pytest.raises(TypeError, match="cannot be overridden"):
        manager.get_agent(
            "tracking",
            services=make_services(),
        )
