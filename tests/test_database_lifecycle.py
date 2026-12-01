from contextlib import asynccontextmanager, contextmanager
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.config import database


class FakePool:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.opened = False
        self.closed = False
        self.wait_timeout = None
        self.exit_args = None
        self.connection_timeout = None
        self.executed_queries = []

    def __enter__(self):
        self.opened = True
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.closed = True
        self.exit_args = (exc_type, exc_value, traceback)

    def wait(self, timeout):
        self.wait_timeout = timeout

    @contextmanager
    def connection(self, timeout=None):
        self.connection_timeout = timeout
        yield SimpleNamespace(execute=self.executed_queries.append)


def test_database_components_share_one_bounded_pool(monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_URL", "postgresql://test/db")
    pools = []
    pool_check = database.ConnectionPool.check_connection

    def make_pool(*args, **kwargs):
        pool = FakePool(*args, **kwargs)
        pools.append(pool)
        return pool

    class PoolFactory:
        check_connection = staticmethod(pool_check)

        def __call__(self, *args, **kwargs):
            return make_pool(*args, **kwargs)

    monkeypatch.setattr(database, "ConnectionPool", PoolFactory())
    checkpointer_context, store_context = database.create_database_components()

    with checkpointer_context as checkpointer:
        with store_context as store:
            assert checkpointer.conn is store.conn
            assert checkpointer.conn is pools[0]
            assert checkpointer.serde._allowed_msgpack_modules == {
                (item.__module__, item.__name__)
                for item in database.ALLOWED_CHECKPOINT_TYPES
            }

    assert len(pools) == 1
    assert pools[0].opened and pools[0].closed
    assert pools[0].wait_timeout == 30
    assert pools[0].kwargs["min_size"] == 1
    assert pools[0].kwargs["max_size"] == 4
    assert pools[0].kwargs["timeout"] == 30
    assert pools[0].kwargs["check"] is pool_check


def test_neon_connection_timeout_matches_verified_direct_probe(monkeypatch) -> None:
    monkeypatch.setattr(
        database,
        "DATABASE_URL",
        "postgresql://user:secret@ep-example-pooler.neon.tech/db?sslmode=require",
    )

    parsed = urlsplit(database.postgres_connection_string())
    query = parse_qs(parsed.query)

    assert parsed.hostname == "ep-example-pooler.neon.tech"
    assert query["sslmode"] == ["require"]
    assert query["connect_timeout"] == ["15"]


def _settings():
    return SimpleNamespace(
        require_complete_configuration=lambda: None,
        configured_cors_origins=[],
    )


def _install_fake_database(monkeypatch, *, checkpointer_setup_error=None):
    pool = FakePool()
    events = []

    def setup_checkpointer():
        if checkpointer_setup_error is not None:
            raise checkpointer_setup_error
        events.append("checkpointer_setup")

    checkpointer = SimpleNamespace(
        conn=pool,
        setup=setup_checkpointer,
    )
    store = SimpleNamespace(setup=lambda: events.append("store_setup"))

    @contextmanager
    def checkpointer_context():
        with pool:
            pool.wait(timeout=30)
            yield checkpointer

    @contextmanager
    def store_context():
        yield store

    monkeypatch.setattr(main, "get_settings", _settings)
    monkeypatch.setattr(
        database,
        "create_database_components",
        lambda: (checkpointer_context(), store_context()),
    )
    def build_fake_graph(actual_checkpointer, actual_store):
        assert actual_checkpointer is checkpointer
        assert actual_store is store
        events.append("graph_built")
        return SimpleNamespace()

    monkeypatch.setattr(
        "backend.agents.graph.build_graph",
        build_fake_graph,
    )
    monkeypatch.setattr(main, "dispose_engine", lambda: None)
    return pool, events


def test_fastapi_lifespan_initializes_and_closes_database_once(monkeypatch) -> None:
    pool, events = _install_fake_database(monkeypatch)
    app = main.create_app()

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert app.state.persistence_initialized is True
        assert events == [
            "checkpointer_setup",
            "store_setup",
            "graph_built",
        ]

    assert pool.closed is True
    assert app.state.persistence_initialized is False
    assert app.state.database_pool is None


def test_fastapi_startup_fails_and_closes_pool_on_setup_error(monkeypatch) -> None:
    pool, _ = _install_fake_database(
        monkeypatch,
        checkpointer_setup_error=RuntimeError("database unavailable"),
    )
    app = main.create_app()

    with pytest.raises(RuntimeError, match="refusing to serve requests"):
        with TestClient(app):
            pytest.fail("Application should not complete startup.")

    assert pool.closed is True
    assert app.state.persistence_initialized is False


def test_health_is_unhealthy_without_initialized_persistence() -> None:
    app = main.create_app()

    @asynccontextmanager
    async def no_lifespan(_app):
        _app.state.lifespan_skipped_for_test = True
        yield

    app.router.lifespan_context = no_lifespan
    app.state.database_pool = None
    app.state.persistence_initialized = False

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "application": "EstateIQ",
        "database_status": "unavailable",
        "persistence_initialized": False,
    }


def test_health_is_unhealthy_when_database_probe_fails() -> None:
    app = main.create_app()

    @asynccontextmanager
    async def no_lifespan(_app):
        _app.state.lifespan_skipped_for_test = True
        yield

    class FailedPool:
        def connection(self, timeout=None):
            self.timeout = timeout
            return self

        def __enter__(self):
            raise OSError("database unavailable")

        def __exit__(self, exc_type, exc_value, traceback):
            self.exit_args = (exc_type, exc_value, traceback)
            return False

    app.router.lifespan_context = no_lifespan
    app.state.database_pool = FailedPool()
    app.state.persistence_initialized = True
    app.state.checkpointer = object()
    app.state.store = object()
    app.state.graph = object()

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "application": "EstateIQ",
        "database_status": "unavailable",
        "persistence_initialized": True,
    }
