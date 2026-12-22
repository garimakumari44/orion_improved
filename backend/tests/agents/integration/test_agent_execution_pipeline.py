"""Integration tests for the canonical agent execution pipeline.

ExecutionEngine -> Worker -> AgentManager -> BaseAgent -> Specialized Agent
"""

import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_services import AgentServices
from app.agents.base.base_agent import BaseAgent
from app.agents.manager.agent_manager import AgentManager
from app.execution.worker import Worker
from app.planning.models.task import Task, TaskType


# ============================================================
# Test Agent
# ============================================================

class PipelineTestAgent(BaseAgent):
    agent_id = "pipeline_test_agent"
    category = "test"
    display_name = "Pipeline Test Agent"
    description = "Tests the canonical execution pipeline."
    capabilities = ["test.pipeline"]

    last_received_context = None
    last_received_services = None

    async def run(self, context: AgentContext) -> AgentResult:
        type(self).last_received_context = context
        type(self).last_received_services = self.services

        return AgentResult.success(
            agent_name=self.agent_id,
            data={
                "message": "Pipeline execution completed",
                "research_id": context.research_id,
            },
        )


class FailingPipelineTestAgent(BaseAgent):
    agent_id = "failing_pipeline_test_agent"
    category = "test"
    display_name = "Failing Pipeline Test Agent"
    description = "Tests failure normalization."
    capabilities = ["test.pipeline.failure"]

    async def run(self, context: AgentContext) -> AgentResult:
        raise RuntimeError("Intentional test failure")


# ============================================================
# Fixtures
# ============================================================

@pytest.fixture
def services():
    return AgentServices(
        llm=None,
        knowledge=None,
        retrieval=None,
        memory=None,
        tools=None,
        mcp=None,
        orchestration=None,
    )


@pytest.fixture
def context(services):
    return AgentContext(
        research_id="pipeline-integration-test",
        research_type="company_research",
        company="Acme Corporation",
        ticker="ACME",
        services=services,
        metadata={
            "execution_id": "execution-test-001",
        },
    )


def make_task(agent_name: str) -> Task:
    return Task(
        id="task-test-001",
        title="Run pipeline integration test",
        description="Execute a registered test agent.",
        task_type=TaskType.ANALYZE,
        agent_name=agent_name,
    )


def make_worker(services, agent_class):
    manager = AgentManager(services=services)

    manager.register(
        name=agent_class.agent_id,
        agent_class=agent_class,
        category="test",
        display_name=agent_class.display_name,
        description=agent_class.description,
        capabilities=agent_class.capabilities,
    )

    return Worker(manager)


# ============================================================
# Successful Execution
# ============================================================

@pytest.mark.asyncio
async def test_worker_executes_registered_agent(services, context):
    worker = make_worker(services, PipelineTestAgent)

    result = await worker.run(
        task=make_task("pipeline_test_agent"),
        context=context,
    )

    assert result.success is True
    assert result.task_id == "task-test-001"
    assert result.execution_id == "execution-test-001"

    assert result.output["message"] == "Pipeline execution completed"

    assert context.current_agent == "pipeline_test_agent"
    assert context.task_id == "task-test-001"

    assert context.get_metadata("execution_id") == "execution-test-001"
    assert context.get_metadata("trace_id")
    assert context.get_metadata("agent_name") == "pipeline_test_agent"

    assert "pipeline_test_agent" in context.agent_results


# ============================================================
# Context Identity
# ============================================================

@pytest.mark.asyncio
async def test_worker_preserves_exact_context_identity(services, context):
    PipelineTestAgent.last_received_context = None

    worker = make_worker(services, PipelineTestAgent)

    result = await worker.run(
        task=make_task("pipeline_test_agent"),
        context=context,
    )

    assert result.success is True

    received_context = PipelineTestAgent.last_received_context

    assert received_context is not None
    assert received_context is context
    assert id(received_context) == id(context)



# ============================================================
# Shared AgentServices Identity
# ============================================================

@pytest.mark.asyncio
async def test_agent_receives_canonical_services_instance(services, context):
    PipelineTestAgent.last_received_context = None
    PipelineTestAgent.last_received_services = None

    worker = make_worker(services, PipelineTestAgent)

    result = await worker.run(
        task=make_task("pipeline_test_agent"),
        context=context,
    )

    assert result.success is True

    received_context = PipelineTestAgent.last_received_context
    received_services = PipelineTestAgent.last_received_services

    assert received_context is context
    assert received_services is services
    assert received_context.services is received_services
    assert received_context.services is context.services


# ============================================================
# Failure Normalization
# ============================================================

@pytest.mark.asyncio
async def test_agent_exception_becomes_failed_task_result(services, context):
    worker = make_worker(
        services,
        FailingPipelineTestAgent,
    )

    result = await worker.run(
        task=make_task("failing_pipeline_test_agent"),
        context=context,
    )

    assert result.success is False
    assert result.task_id == "task-test-001"
    assert result.execution_id == "execution-test-001"

    assert result.error is not None
    assert "Intentional test failure" in result.error

    assert "failing_pipeline_test_agent" in context.agent_results

    agent_result = context.get_result(
        "failing_pipeline_test_agent"
    )

    assert agent_result is not None
    assert agent_result.failed


# ============================================================
# Missing Execution Identity
# ============================================================

@pytest.mark.asyncio
async def test_worker_rejects_context_without_execution_id(services):
    context = AgentContext(
        research_id="pipeline-integration-test",
        services=services,
    )

    worker = make_worker(services, PipelineTestAgent)

    with pytest.raises(ValueError, match="execution_id"):
        await worker.run(
            task=make_task("pipeline_test_agent"),
            context=context,
        )
