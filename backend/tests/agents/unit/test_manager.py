from types import SimpleNamespace

from app.agents.base.agent_services import AgentServices
from app.agents.manager.agent_manager import AgentManager


def test_canonical_agent_manager_initializes_with_shared_services():
    services = AgentServices(
        llm=SimpleNamespace(),
        knowledge=SimpleNamespace(),
        retrieval=SimpleNamespace(),
        memory=SimpleNamespace(),
        tools=SimpleNamespace(),
        mcp=SimpleNamespace(),
        orchestration=SimpleNamespace(),
    )

    manager = AgentManager(services=services)

    assert manager.services is services