from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from langgraph.types import Command
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.dependencies import get_db
from backend.db.base import Base
from backend.db.models import User
from backend import main as app_module
from backend.main import create_app
from backend.services import authentication


TEST_SECRET = "unit-test-jwt-signing-key-with-32-bytes-minimum"


class FakeGraph:
    def __init__(self):
        self.snapshots = {}
        self.update_state_calls = []
        self.invoke_calls = []
        self.get_state_calls = []

    def update_state(self, config, values):
        self.update_state_calls.append((config, values))
        thread_id = config["configurable"]["thread_id"]
        self.snapshots[thread_id] = SimpleNamespace(
            values=dict(values),
            next=("preference_extraction",),
            tasks=[],
        )

    def invoke(self, state, config):
        self.invoke_calls.append((state, config))
        thread_id = config["configurable"]["thread_id"]
        user_id = config["configurable"]["user_id"]
        if isinstance(state, Command):
            result = {
                "user_id": user_id,
                "status": "completed",
                "report": {"executive_summary": "Research complete."},
            }
            next_nodes = ()
        else:
            result = {
                "user_id": user_id,
                "status": "needs_clarification",
                "missing_fields": ["property_type"],
                "__interrupt__": [
                    SimpleNamespace(value={
                        "message": "Please specify a property type."
                    })
                ],
            }
            next_nodes = ("clarification",)
        self.snapshots[thread_id] = SimpleNamespace(
            values=result,
            next=next_nodes,
            tasks=[],
        )
        return result

    def get_state(self, config):
        self.get_state_calls.append(config)
        thread_id = config["configurable"]["thread_id"]
        return self.snapshots.get(
            thread_id,
            SimpleNamespace(values={}, next=(), tasks=[]),
        )


class FakeStore:
    def __init__(self):
        self.get_calls = []
        self.put_calls = []
        self.value = {
            "budget_inr": 6_000_000,
            "preferred_cities": ["Delhi"],
            "property_type": "apartment",
            "investment_horizon_years": 7,
            "risk_tolerance": "medium",
        }

    def get(self, namespace, key):
        self.get_calls.append((namespace, key))
        if self.value is None:
            return None
        return SimpleNamespace(value=self.value)

    def put(self, namespace, key, value):
        self.put_calls.append((namespace, key, value))
        self.value = value


class FakeCheckpointer:
    def __init__(self):
        self.deleted_threads = []

    def get_tuple(self, config):
        return None

    def delete_thread(self, thread_id):
        self.deleted_threads.append(thread_id)


class FakeConnectionPool:
    @contextmanager
    def connection(self, timeout=None):
        yield SimpleNamespace(execute=lambda query: None)


@pytest.fixture
def client(monkeypatch):
    settings = SimpleNamespace(
        jwt_secret_key=SecretStr(TEST_SECRET),
        jwt_algorithm="HS256",
        access_token_expire_minutes=30,
        require_jwt_configuration=lambda: None,
    )
    monkeypatch.setattr(authentication, "get_settings", lambda: settings)

    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    def override_get_db():
        with test_session_factory() as db:
            yield db

    app = create_app()

    @asynccontextmanager
    async def no_lifespan(_app):
        yield

    app.router.lifespan_context = no_lifespan
    app.dependency_overrides[get_db] = override_get_db
    app.state.graph = FakeGraph()
    app.state.store = FakeStore()
    app.state.checkpointer = FakeCheckpointer()
    app.state.database_pool = FakeConnectionPool()
    app.state.persistence_initialized = True
    app.state.test_session_factory = test_session_factory

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    engine.dispose()


def _register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Harsh Rawat",
            "email": email,
            "password": "StrongPassword123",
        },
    )
    assert response.status_code == 201
    return response.json()


def _login(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_health_endpoint_reports_database_status(client) -> None:
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["docs"] == "/docs"

    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "application": "EstateIQ",
        "database_status": "connected",
        "persistence_initialized": True,
    }


def test_preferences_put_cors_preflight_is_allowed(monkeypatch) -> None:
    frontend_origin = "https://estateiq-4fnb.onrender.com"
    monkeypatch.setattr(
        app_module,
        "get_settings",
        lambda: SimpleNamespace(configured_cors_origins=[frontend_origin]),
    )
    app = create_app()

    @asynccontextmanager
    async def no_lifespan(_app):
        yield

    app.router.lifespan_context = no_lifespan

    with TestClient(app) as test_client:
        response = test_client.options(
            "/api/v1/preferences/me",
            headers={
                "Origin": frontend_origin,
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == frontend_origin
    assert "PUT" in response.headers["access-control-allow-methods"]


def test_registration_returns_safe_user_and_hashes_password(client) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "  Harsh Rawat  ",
            "email": "Harsh@Example.com",
            "password": "StrongPassword123",
        },
    )

    assert response.status_code == 201
    assert response.json()["full_name"] == "Harsh Rawat"
    assert response.json()["email"] == "harsh@example.com"
    assert "hashed_password" not in response.json()
    assert "password" not in response.json()

    with client.app.state.test_session_factory() as db:
        user = db.query(User).filter_by(email="harsh@example.com").one()
        assert user.hashed_password != "StrongPassword123"
        assert user.hashed_password.startswith("$argon2id$")
        assert PasswordHasher().verify(
            user.hashed_password,
            "StrongPassword123",
        )


def test_registration_rejects_duplicate_invalid_email_and_weak_password(
    client,
) -> None:
    _register(client, "Duplicate@Example.com")
    duplicate = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Another User",
            "email": "duplicate@example.com",
            "password": "AnotherStrong123",
        },
    )
    assert duplicate.status_code == 409

    invalid_email = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Invalid Email",
            "email": "not-an-email",
            "password": "StrongPassword123",
        },
    )
    assert invalid_email.status_code == 422

    weak_password = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Weak Password",
            "email": "weak@example.com",
            "password": "short",
        },
    )
    assert weak_password.status_code == 422


def test_login_accepts_credentials_and_rejects_wrong_unknown_or_inactive(
    client,
) -> None:
    user = _register(client, "active@example.com")
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "ACTIVE@example.com",
            "password": "StrongPassword123",
        },
    )
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["expires_in"] == 1800
    assert response.json()["user"]["id"] == user["id"]
    assert "hashed_password" not in response.json()["user"]

    wrong_password = client.post(
        "/api/v1/auth/login",
        json={"email": "active@example.com", "password": "WrongPassword123"},
    )
    unknown_user = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@example.com", "password": "WrongPassword123"},
    )
    assert wrong_password.status_code == 401
    assert unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()

    with client.app.state.test_session_factory() as db:
        db.add(User(
            full_name="Inactive User",
            email="inactive@example.com",
            hashed_password=authentication.hash_password("StrongPassword123"),
            is_active=False,
        ))
        db.commit()
    inactive = client.post(
        "/api/v1/auth/login",
        json={
            "email": "inactive@example.com",
            "password": "StrongPassword123",
        },
    )
    assert inactive.status_code == 401
    with client.app.state.test_session_factory() as db:
        inactive_user = db.query(User).filter_by(
            email="inactive@example.com"
        ).one()
        inactive_token, _ = authentication.create_access_token(
            inactive_user.id
        )
    assert client.get(
        "/api/v1/auth/me",
        headers=_auth(inactive_token),
    ).status_code == 401


def test_bearer_auth_validates_missing_invalid_and_expired_tokens(client):
    user = _register(client, "token@example.com")
    token = _login(client, "token@example.com")
    current_user = client.get("/api/v1/auth/me", headers=_auth(token))
    assert current_user.status_code == 200
    assert current_user.json()["id"] == user["id"]
    claims = jwt.decode(
        token,
        TEST_SECRET,
        algorithms=["HS256"],
    )
    assert claims["sub"] == user["id"]
    assert claims["type"] == "access"
    assert claims["exp"] > datetime.now(timezone.utc).timestamp()

    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get(
        "/api/v1/auth/me",
        headers=_auth("not-a-jwt"),
    ).status_code == 401

    now = datetime.now(timezone.utc)
    expired_token = jwt.encode(
        {
            "sub": user["id"],
            "type": "access",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        TEST_SECRET,
        algorithm="HS256",
    )
    assert client.get(
        "/api/v1/auth/me",
        headers=_auth(expired_token),
    ).status_code == 401


def test_logout_explains_stateless_token_expiry(client):
    _register(client, "logout@example.com")
    token = _login(client, "logout@example.com")
    response = client.post("/api/v1/auth/logout", headers=_auth(token))
    assert response.status_code == 200
    assert "remains valid until it expires" in response.json()["message"]


def test_sessions_are_owned_paginated_and_bound_to_graph_user(client):
    alice = _register(client, "alice@example.com")
    alice_token = _login(client, "alice@example.com")
    bob = _register(client, "bob@example.com")
    bob_token = _login(client, "bob@example.com")

    first = client.post(
        "/api/v1/research/sessions",
        json={"title": "First research"},
        headers=_auth(alice_token),
    )
    second = client.post(
        "/api/v1/research/sessions",
        json={"title": "Second research"},
        headers=_auth(alice_token),
    )
    bob_session = client.post(
        "/api/v1/research/sessions",
        json={"user_id": alice["id"], "title": "Bob research"},
        headers=_auth(bob_token),
    )
    assert first.status_code == second.status_code == bob_session.status_code == 201

    first_data, second_data, bob_data = (
        first.json(),
        second.json(),
        bob_session.json(),
    )
    assert UUID(first_data["thread_id"])
    assert UUID(second_data["thread_id"])
    assert UUID(bob_data["thread_id"])
    assert len({
        first_data["thread_id"],
        second_data["thread_id"],
        bob_data["thread_id"],
    }) == 3
    assert first_data["user_id"] == alice["id"]
    assert bob_data["user_id"] == bob["id"]

    graph = client.app.state.graph
    for config, values in graph.update_state_calls:
        assert config["configurable"]["user_id"] == values["user_id"]
    assert graph.update_state_calls[0][0]["configurable"]["user_id"] == alice["id"]

    history = client.get(
        "/api/v1/research/sessions?limit=1&offset=0",
        headers=_auth(alice_token),
    )
    assert history.status_code == 200
    assert history.json()["total"] == 2
    assert len(history.json()["items"]) == 1
    assert all(
        item["thread_id"] != bob_data["thread_id"]
        for item in history.json()["items"]
    )
    assert client.get(
        "/api/v1/research/sessions",
        headers=_auth(bob_token),
    ).json()["total"] == 1


def test_session_generation_resume_and_delete_reuse_owned_thread(client):
    _register(client, "owner@example.com")
    token = _login(client, "owner@example.com")
    headers = _auth(token)
    created = client.post(
        "/api/v1/research/sessions",
        json={},
        headers=headers,
    ).json()
    thread_id = created["thread_id"]

    generated = client.post(
        f"/api/v1/research/sessions/{thread_id}/generate",
        json={"query": "I want to invest 60 lakh in Delhi."},
        headers=headers,
    )
    assert generated.status_code == 200
    assert generated.json()["status"] == "needs_clarification"
    assert generated.json()["message"] == "Please specify a property type."

    resumed = client.post(
        f"/api/v1/research/sessions/{thread_id}/resume",
        json={"answer": "I prefer apartments."},
        headers=headers,
    )
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "completed"
    assert resumed.json()["report"]["executive_summary"] == "Research complete."

    graph = client.app.state.graph
    assert len(graph.invoke_calls) == 2
    for _, config in graph.invoke_calls:
        assert config["configurable"] == {
            "thread_id": thread_id,
            "user_id": created["user_id"],
        }

    detail = client.get(
        f"/api/v1/research/sessions/{thread_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["research"]["status"] == "completed"

    deleted = client.delete(
        f"/api/v1/research/sessions/{thread_id}",
        headers=headers,
    )
    assert deleted.status_code == 200
    assert client.app.state.checkpointer.deleted_threads == [thread_id]
    assert client.get(
        f"/api/v1/research/sessions/{thread_id}",
        headers=headers,
    ).status_code == 404


def test_created_session_cannot_be_resumed_before_clarification(client):
    _register(client, "not-interrupted@example.com")
    token = _login(client, "not-interrupted@example.com")
    session = client.post(
        "/api/v1/research/sessions",
        json={},
        headers=_auth(token),
    ).json()
    response = client.post(
        f"/api/v1/research/sessions/{session['thread_id']}/resume",
        json={"answer": "Apartments."},
        headers=_auth(token),
    )
    assert response.status_code == 409
    assert client.app.state.graph.invoke_calls == []


def test_user_cannot_generate_resume_read_or_delete_another_users_session(
    client,
) -> None:
    _register(client, "owner-a@example.com")
    token_a = _login(client, "owner-a@example.com")
    _register(client, "owner-b@example.com")
    token_b = _login(client, "owner-b@example.com")
    session = client.post(
        "/api/v1/research/sessions",
        json={},
        headers=_auth(token_a),
    ).json()
    graph = client.app.state.graph
    previous_invokes = len(graph.invoke_calls)
    previous_reads = len(graph.get_state_calls)
    thread_id = session["thread_id"]

    responses = [
        client.post(
            f"/api/v1/research/sessions/{thread_id}/generate",
            json={"query": "Research this locality."},
            headers=_auth(token_b),
        ),
        client.post(
            f"/api/v1/research/sessions/{thread_id}/resume",
            json={"answer": "Apartments."},
            headers=_auth(token_b),
        ),
        client.get(
            f"/api/v1/research/sessions/{thread_id}",
            headers=_auth(token_b),
        ),
        client.delete(
            f"/api/v1/research/sessions/{thread_id}",
            headers=_auth(token_b),
        ),
    ]
    assert [response.status_code for response in responses] == [
        404,
        404,
        404,
        404,
    ]
    assert len(graph.invoke_calls) == previous_invokes
    assert len(graph.get_state_calls) == previous_reads
    assert client.app.state.checkpointer.deleted_threads == []


def test_preferences_and_logout_are_authenticated_and_user_scoped(client):
    user = _register(client, "prefs@example.com")
    token = _login(client, "prefs@example.com")
    response = client.get("/api/v1/preferences/me", headers=_auth(token))
    assert response.status_code == 200
    assert response.json()["user_id"] == user["id"]
    assert client.app.state.store.get_calls[-1][0] == (
        "users",
        user["id"],
        "investment_preferences",
    )
    assert client.get("/api/v1/preferences/me").status_code == 401
    assert client.get(
        f"/api/v1/preferences/{uuid4()}",
        headers=_auth(token),
    ).status_code == 404


def test_post_preferences_creates_profile_and_rejects_duplicate(client):
    user = _register(client, "create-prefs@example.com")
    token = _login(client, "create-prefs@example.com")
    store = client.app.state.store
    store.value = None
    preferences = {
        "budget_inr": 8_000_000,
        "preferred_cities": ["Pune"],
        "preferred_localities": [],
        "property_type": "apartment",
        "investment_horizon_years": 5,
        "risk_tolerance": "medium",
    }

    response = client.post(
        "/api/v1/preferences/me",
        json=preferences,
        headers=_auth(token),
    )

    assert response.status_code == 201
    assert response.json() == {
        "user_id": user["id"],
        "preferences": preferences,
    }
    assert store.value == preferences

    duplicate = client.post(
        "/api/v1/preferences/me",
        json=preferences,
        headers=_auth(token),
    )
    assert duplicate.status_code == 409


def test_put_preferences_replaces_saved_profile(client):
    user = _register(client, "update-prefs@example.com")
    token = _login(client, "update-prefs@example.com")
    preferences = {
        "budget_inr": 12_000_000,
        "preferred_cities": ["Pune"],
        "preferred_localities": [],
        "property_type": "independent_house",
        "investment_horizon_years": 10,
        "risk_tolerance": "low",
    }

    response = client.put(
        "/api/v1/preferences/me",
        json=preferences,
        headers=_auth(token),
    )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": user["id"],
        "preferences": preferences,
    }
    assert client.app.state.store.value == preferences
    assert client.app.state.store.put_calls[-1][0] == (
        "users",
        user["id"],
        "investment_preferences",
    )


def test_preference_writes_require_authentication_and_validate_body(client):
    payload = {
        "budget_inr": 8_000_000,
        "preferred_cities": ["Pune"],
        "preferred_localities": [],
        "property_type": "apartment",
        "investment_horizon_years": 5,
    }

    assert client.post(
        "/api/v1/preferences/me",
        json=payload,
    ).status_code == 401
    assert client.put(
        "/api/v1/preferences/me",
        json={**payload, "property_type": "villa"},
        headers=_auth(_login(
            client,
            _register(client, "invalid-prefs@example.com")["email"],
        )),
    ).status_code == 422


def test_legacy_research_path_is_also_protected_and_owner_checked(client):
    _register(client, "legacy-owner@example.com")
    owner_token = _login(client, "legacy-owner@example.com")
    _register(client, "legacy-other@example.com")
    other_token = _login(client, "legacy-other@example.com")
    session = client.post(
        "/api/v1/research/sessions",
        json={},
        headers=_auth(owner_token),
    ).json()

    unauthenticated = client.post(
        "/api/v1/research",
        json={
            "thread_id": session["thread_id"],
            "query": "Research this locality.",
        },
    )
    unauthenticated_session_route = client.post(
        f"/api/v1/research/sessions/{session['thread_id']}/generate",
        json={"query": "Research this locality."},
    )
    other_user = client.post(
        "/api/v1/research",
        json={
            "user_id": session["user_id"],
            "thread_id": session["thread_id"],
            "query": "Research this locality.",
        },
        headers=_auth(other_token),
    )
    assert unauthenticated.status_code == 401
    assert unauthenticated_session_route.status_code == 401
    assert other_user.status_code == 404
