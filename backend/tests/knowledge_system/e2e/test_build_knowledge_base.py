import pytest

from app.knowledge_system.manager import KnowledgeSystem


@pytest.mark.asyncio
async def test_knowledge_system_initializes_and_shuts_down():
    system = KnowledgeSystem()

    assert system.initialized is False

    await system.initialize()

    assert system.initialized is True

    await system.shutdown()

    assert system.initialized is False


@pytest.mark.asyncio
async def test_knowledge_system_initialization_is_idempotent():
    system = KnowledgeSystem()

    await system.initialize()
    first_state = system.initialized

    await system.initialize()

    assert first_state is True
    assert system.initialized is True

    await system.shutdown()
