from app.agents.base.registry import AgentRegistry


def test_canonical_agent_registry_initializes():
    registry = AgentRegistry()

    assert registry.list_agent_names() == []
    assert registry.validate() is None