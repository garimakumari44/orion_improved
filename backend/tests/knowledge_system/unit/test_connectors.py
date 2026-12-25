import pytest

from app.knowledge_system.connectors.base import (
    BaseConnector,
    ConnectorResult,
)
from app.knowledge_system.connectors.manager import ConnectorManager


class FakeConnector(BaseConnector):
    name = "fake"

    def __init__(self, name="fake"):
        super().__init__()
        self.name = name
        self.initialize_calls = 0
        self.connect_calls = 0
        self.fetch_calls = []
        self.close_calls = 0

    async def connect(self):
        self.connect_calls += 1
        return True

    async def fetch(self, query=None, **kwargs):
        self.fetch_calls.append((query, kwargs))
        return ConnectorResult(
            source=self.name,
            data={"query": query, **kwargs},
        )

    async def initialize(self):
        self.initialize_calls += 1

    async def close(self):
        self.close_calls += 1


class SyncInitializeConnector(FakeConnector):
    name = "sync_initialize"

    def initialize(self):
        self.initialize_calls += 1


def test_connector_manager_registers_and_resolves_instance():
    manager = ConnectorManager()
    connector = FakeConnector()

    manager.register(connector)

    assert manager.get("fake") is connector
    assert manager.connectors["fake"] is connector


def test_connector_manager_rejects_duplicate_name():
    manager = ConnectorManager()

    manager.register(FakeConnector())

    with pytest.raises(ValueError, match="already exists"):
        manager.register(FakeConnector())


def test_connector_manager_get_rejects_unknown_name():
    manager = ConnectorManager()

    with pytest.raises(KeyError, match="not found"):
        manager.get("missing")


def test_connector_manager_unregister_removes_connector():
    manager = ConnectorManager()
    connector = FakeConnector()

    manager.register(connector)
    manager.unregister("fake")

    assert "fake" not in manager.connectors


@pytest.mark.asyncio
async def test_connector_manager_initializes_async_connectors():
    manager = ConnectorManager()
    connector = FakeConnector()

    manager.register(connector)

    await manager.initialize()

    assert connector.initialize_calls == 1


@pytest.mark.asyncio
async def test_connector_manager_initializes_sync_connectors():
    manager = ConnectorManager()
    connector = SyncInitializeConnector()

    manager.register(connector)

    await manager.initialize()

    assert connector.initialize_calls == 1


@pytest.mark.asyncio
async def test_connector_manager_fetch_forwards_query_and_kwargs():
    manager = ConnectorManager()
    connector = FakeConnector()

    manager.register(connector)

    result = await manager.fetch(
        "fake",
        query="revenue growth",
        limit=5,
    )

    assert isinstance(result, ConnectorResult)
    assert result.source == "fake"
    assert result.data == {
        "query": "revenue growth",
        "limit": 5,
    }
    assert connector.fetch_calls == [
        ("revenue growth", {"limit": 5})
    ]


@pytest.mark.asyncio
async def test_connector_manager_health_check_returns_connector_status():
    manager = ConnectorManager()
    connector = FakeConnector()

    manager.register(connector)

    results = await manager.health_check()

    assert "fake" in results
    assert results["fake"]["connector"] == "fake"
    assert results["fake"]["status"] == "healthy"
    assert connector.connect_calls == 1


@pytest.mark.asyncio
async def test_connector_manager_shutdown_closes_all_connectors():
    manager = ConnectorManager()
    first = FakeConnector("first")
    second = FakeConnector("second")

    manager.register(first)
    manager.register(second)

    await manager.shutdown()

    assert first.close_calls == 1
    assert second.close_calls == 1