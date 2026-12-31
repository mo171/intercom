"""Who may find what. The rule under test: a user finds only their own workspace's passages, in
groups they belong to. Each test tries to break it. tests/test_store.py checks the same rule
inside the database."""

import time
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import SecretStr, ValidationError

from app.api.main import create_app
from app.api.services import assemble
from app.auth import (
    AccessDenied,
    InvalidToken,
    User,
    UserStore,
    issue_token,
    read_token,
    scope_of,
)
from app.config import Settings
from app.graph.builder import build_graph
from app.store import Scope
from app.store.files import StoredFile
from app.store.memory import MemoryStore
from tests.fakes import KeywordEmbeddings, retriever_for

SECRET = "a-test-secret-that-is-long-enough-0123456789"
LEAVE = "# Leave\n\n## Annual leave\n\nEvery full-time employee receives {days} days of leave.\n"
BANDS = "# Salary bands\n\n## Bands\n\nBand B3 pays between 94,000 and 130,000 USD a year.\n"
ANSWER = '{"answerable": true, "answer": "Here is what I found.", "citations": []}'


class RuleLLM(BaseChatModel):
    """Routes every question to `route`; answers every other prompt with ANSWER."""

    route: str = "documents"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        text = " ".join(str(m.content) for m in messages)
        reply = self.route if "You sort the user's latest message" in text else ANSWER
        return ChatResult(generations=[ChatGeneration(message=AIMessage(reply))])

    @property
    def _llm_type(self) -> str:
        return "rule"


# ---------------------------------------------------------------
# Who: users, keys, tokens
# ---------------------------------------------------------------
def test_api_keys_are_stored_only_as_hashes():
    store = UserStore.in_memory()
    alice = store.add("northwind", "alice", "admin", ["hr", "everyone"])
    key = store.new_key(alice.id)

    assert key.startswith("dm_") and len(key) > 40
    assert alice.groups == ("hr",) and alice.can_read() == ["everyone", "hr"]
    assert store.user_for_key(key) == alice
    stored = [row[0] for row in store.db.execute("SELECT key_hash FROM movinmind_api_keys")]
    assert key not in stored and len(stored[0]) == 64  # SHA-256, never the key itself
    assert store.user_for_key(key + "x") is None and store.user_for_key("sk-other") is None
    assert store.revoke_keys(alice.id) == 1 and store.user_for_key(key) is None


def test_names_are_checked_before_they_reach_metadata_or_folders():
    store = UserStore.in_memory()
    for tenant in ["../etc", "North Wind", "", "x" * 41]:
        with pytest.raises(ValueError):
            store.add(tenant, "alice")
    with pytest.raises(ValueError):
        store.add("northwind", "alice", role="owner")
    with pytest.raises(ValueError):
        store.add("northwind", "alice", groups=["HR team"])


def test_a_token_says_who_and_cannot_be_forged_or_reused_late():
    alice = User("northwind:alice", "northwind", "alice", "admin", ("hr",))
    token, seconds = issue_token(alice, SECRET, minutes=5)
    assert seconds == 300 and read_token(token, SECRET) == alice

    claims = jwt.decode(token, options={"verify_signature": False})  # readable by anyone
    for forged in [
        jwt.encode({**claims, "tenant": "bramblewood"}, "another-secret-" * 3, "HS256"),
        jwt.encode({**claims, "role": "admin"}, None, algorithm="none"),  # unsigned
        token[:-2] + ("AA" if not token.endswith("AA") else "BB"),  # a changed signature
        jwt.encode({**claims, "exp": int(time.time()) - 10}, SECRET, "HS256"),  # expired
        "not-a-token",
    ]:
        with pytest.raises(InvalidToken):
            read_token(forged, SECRET)


def test_auth_on_needs_a_long_secret():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, auth="on", jwt_secret="short")
    assert Settings(_env_file=None, auth="on", jwt_secret=SECRET).auth == "on"


# ---------------------------------------------------------------
# What: the scope
# ---------------------------------------------------------------
NORTH, BRAMBLE = str(uuid4()), str(uuid4())


def test_the_scope_comes_from_the_user():
    alice = User(f"{NORTH}:alice", NORTH, "alice", "admin", ("hr",))
    assert scope_of(alice) == Scope(UUID(NORTH), ("everyone", "hr"))
    with pytest.raises(AccessDenied):
        scope_of(User("northwind:bob", "northwind", "bob"))  # not a workspace id


def test_there_is_no_scope_without_a_workspace():
    for bad in (None, "", NORTH, 1):
        with pytest.raises(TypeError):
            Scope(bad)
    with pytest.raises(ValueError):
        Scope(UUID(NORTH), ())


@pytest.mark.parametrize("scope", [None, NORTH, {"tenant": NORTH}])
def test_a_search_without_a_scope_is_refused(scope):
    with pytest.raises(PermissionError):
        retriever_for(MemoryStore()).invoke("leave", scope=scope)
    with pytest.raises(PermissionError):
        retriever_for(MemoryStore()).invoke("leave")


def test_the_graph_cannot_search_without_a_scope_either():
    graph = build_graph(RuleLLM(), retriever_for(MemoryStore()))
    with pytest.raises(PermissionError):
        graph.invoke({"question": "How much leave?"})


# ---------------------------------------------------------------
# The API, end to end
# ---------------------------------------------------------------
@pytest.fixture
def api(settings, tmp_path):
    """An AUTH=on server with alice (Northwind admin, hr), bob (Northwind member) and carol
    (Bramblewood admin). Both companies have a file of the SAME name. Yields (client, {name:
    api key}, store, {source name: id})."""
    on = settings.model_copy(update={"auth": "on", "jwt_secret": SecretStr(SECRET),
                                     "reranker": "none", "top_k": 10, "dev_workspace_id": ""})
    users, keys, store, ids, disk = UserStore.in_memory(), {}, MemoryStore(), {}, {}

    class Disk:
        def read(self, key, max_bytes):
            return StoredFile(disk[key], None)

    services = assemble(on, RuleLLM(), KeywordEmbeddings(), store, Disk(), users)
    for tenant, name, role, groups in [(NORTH, "alice", "admin", ["hr"]),
                                       (NORTH, "bob", "member", []),
                                       (BRAMBLE, "carol", "admin", [])]:
        keys[name] = users.new_key(users.add(tenant, name, role, groups).id)
    with TestClient(create_app(services), raise_server_exceptions=False) as client:
        for who, name, text, group in [
                ("alice", "north", LEAVE.format(days=24), "everyone"),
                ("alice", "bands", BANDS, "hr"),
                ("carol", "bramble", LEAVE.format(days=30), "everyone")]:
            disk[f"{name}.md"] = text.encode()
            workspace = UUID(BRAMBLE if who == "carol" else NORTH)
            ids[name] = store.add_source(workspace, "handbook.md", group=group,
                                         storage_key=f"{name}.md")
            response = client.post("/ingest", headers={"X-API-Key": keys[who]},
                                   json={"source_id": str(ids[name])})
            assert response.json()["status"] == "ready", response.text
        yield client, keys, store, ids


def key(keys: dict, name: str) -> dict:
    return {"X-API-Key": keys[name]}


def sources(client, headers, message="leave and salary bands", **body) -> set[str]:
    response = client.post("/chat", headers=headers, json={"message": message, **body})
    assert response.status_code == 200, response.text
    return {s["text"].strip().splitlines()[-1] for s in response.json()["sources"]}


def test_nothing_without_signing_in(api):
    client, _, _, ids = api
    assert client.get("/health").json()["auth"] == "on"  # open: tells clients to sign in
    for method, path, body in [("POST", "/chat", {"message": "hi"}), ("GET", "/me", None),
                               ("POST", "/chat/stream", {"message": "hi"}),
                               ("POST", "/ingest", {"source_id": str(ids["north"])})]:
        response = client.request(method, path, json=body)
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "not_authenticated"
    response = client.get("/me", headers={"X-API-Key": "dm_not-a-real-key"})
    assert response.json()["error"]["code"] == "invalid_api_key"


def test_a_key_buys_a_token_and_the_token_says_who(api):
    client, keys, _, _ = api
    response = client.post("/auth/token", headers=key(keys, "alice"))
    body = response.json()
    assert response.status_code == 200 and body["token_type"] == "bearer"
    assert body["user"] == {"id": f"{NORTH}:alice", "tenant": NORTH, "name": "alice",
                            "role": "admin", "groups": ["everyone", "hr"]}
    bearer = {"Authorization": f"Bearer {body['access_token']}"}
    assert client.get("/me", headers=bearer).json()["id"] == f"{NORTH}:alice"

    tampered = {"Authorization": f"Bearer {body['access_token'][:-3]}abc"}
    response = client.get("/me", headers=tampered)
    assert (response.status_code, response.json()["error"]["code"]) == (401, "invalid_token")
    assert client.post("/auth/token").status_code == 401


def test_each_user_finds_only_their_workspace_and_groups(api):
    client, keys, _, _ = api
    alice, bob, carol = (key(keys, n) for n in ("alice", "bob", "carol"))
    assert sources(client, alice) == {
        "Every full-time employee receives 24 days of leave.",
        "Band B3 pays between 94,000 and 130,000 USD a year."}
    assert sources(client, bob) == {"Every full-time employee receives 24 days of leave."}
    assert sources(client, carol) == {"Every full-time employee receives 30 days of leave."}


def test_streaming_keeps_to_the_scope_too(api):
    client, keys, _, _ = api
    response = client.post("/chat/stream", headers=key(keys, "carol"),
                           json={"message": "leave"})
    assert response.status_code == 200
    assert "30 days" in response.text and "24 days" not in response.text


@pytest.mark.parametrize("extra", [
    {"workspace_id": BRAMBLE}, {"tenant": BRAMBLE}, {"scope": {"workspace_id": BRAMBLE}},
    {"groups": ["hr"]}, {"filters": {"tenant": [BRAMBLE]}}])
def test_a_request_cannot_choose_its_own_scope(api, extra):
    """It is refused, not ignored: whoever sends it learns that at once."""
    client, keys, _, ids = api
    for path, body in [("/chat", {"message": "leave"}),
                       ("/ingest", {"source_id": str(ids["north"])})]:
        response = client.post(path, headers=key(keys, "alice"), json={**body, **extra})
        assert response.status_code == 422, path


def test_only_an_admin_indexes_and_only_their_own_workspace(api):
    client, keys, store, ids = api
    before = store.sources[ids["north"]].revision
    body = {"source_id": str(ids["north"])}
    assert client.post("/ingest", headers=key(keys, "bob"), json=body).status_code == 403
    response = client.post("/ingest", headers=key(keys, "carol"), json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (404, "source_not_found")
    assert store.sources[ids["north"]].revision == before  # untouched
