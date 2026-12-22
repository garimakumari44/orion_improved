
from types import SimpleNamespace

import pytest

from app.agents.base.base_agent import BaseAgent
from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult, AgentStatus
from app.agents.base.agent_services import AgentServices


def make_services():
    """
    Build a valid AgentServices dependency container.

    The runtime contract requires all seven core dependencies.
    Lightweight objects are sufficient for these lifecycle tests
    because the test agents do not call the services themselves.
    """
    return AgentServices(
        llm=SimpleNamespace(),
        knowledge=SimpleNamespace(),
        retrieval=SimpleNamespace(),
        memory=SimpleNamespace(),
        tools=SimpleNamespace(),
        mcp=SimpleNamespace(),
        orchestration=SimpleNamespace(),
    )


class SuccessAgent(BaseAgent):
    agent_id = "success"
    async def run(self, context: AgentContext) -> AgentResult:
        context.set_data("result", 123)
        context.set_memory("cached", True)

        return AgentResult.success(
            agent_name="success",
            data={"success": True},
            task_id=context.task_id,
        )


class FailureAgent(BaseAgent):
    agent_id = "failure"
    async def run(self, context: AgentContext) -> AgentResult:
        raise RuntimeError("agent failed")


@pytest.mark.asyncio
async def test_run_success():
    services = make_services()

    context = AgentContext(
        query="hello",
        task_id="task-success",
        task_type="testing",
        services=services,
    )

    agent = SuccessAgent(services=services)

    result = await agent.execute(context)

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.COMPLETED
    assert result.data == {"success": True}
    assert result.agent_name == "success"
    assert result.task_id == "task-success"

    assert context.get_data("result") == 123
    assert context.get_memory("cached") is True

    assert context.get_result("success") is result


@pytest.mark.asyncio
async def test_run_failure():
    services = make_services()

    context = AgentContext(
        query="hello",
        task_id="task-failure",
        task_type="testing",
        services=services,
    )

    agent = FailureAgent(services=services)

    result = await agent.execute(context)

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.FAILED
    assert result.agent_name == "failure"
    assert "agent failed" in str(result.error)

    assert context.get_result("failure") is result


def test_agent_services_identity():
    services = make_services()
    agent = SuccessAgent(services=services)

    assert agent.services is services


def test_agent_context_helpers():
    context = AgentContext(query="AI")

    context.set_data("summary", "done")
    context.set_memory("company", "OpenAI")
    context.add_evidence({"claim": "Example claim"})
    context.add_citation("https://example.com")

    assert context.get_data("summary") == "done"
    assert context.get_memory("company") == "OpenAI"
    assert context.evidence == [{"claim": "Example claim"}]
    assert context.citations == ["https://example.com"]


@pytest.mark.asyncio
async def test_execute_rejects_different_services_instance():
    agent_services = make_services()
    context_services = make_services()

    agent = SuccessAgent(services=agent_services)

    context = AgentContext(
        task_id="task-identity",
        task_type="testing",
        services=context_services,
    )

    result = await agent.execute(context)

    assert result.status == AgentStatus.FAILED
    assert "services" in str(result.error).lower()
