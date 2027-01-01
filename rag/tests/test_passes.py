"""Who may ask, and for which workspace. Every test tries to get in, or to get at another
workspace. tests/test_store.py tries the same inside the database."""

import base64
import json
import os
import shutil
import subprocess
import time
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.api.services import assemble
from app.auth import InvalidPass, PassReader
from app.auth.passes import public_keys
from app.config import ROOT
from app.graph.builder import build_graph
from app.store import Scope
from app.store.files import StoredFile
from app.store.memory import MemoryStore
from scripts.dev_pass import make_keys, sign_pass
from tests.fakes import (
    KeywordEmbeddings,
    RuleLLM,
    ScriptedLLM,
    answer_json,
    choice_json,
    retriever_for,
    run_graph,
    understood_json,
)

PRIVATE, PUBLIC = make_keys("k1")
STRANGER, _ = make_keys("k1")  # the same id, another key
SHOP, OTHER = str(uuid4()), str(uuid4())
READER = PassReader(public_keys(PUBLIC))


def now(offset: int = 0) -> int:
    return int(time.time()) + offset


# ---------------------------------------------------------------
# Reading a pass
# ---------------------------------------------------------------
def test_a_good_pass_says_who_and_for_what():
    found = READER.read(sign_pass(PRIVATE, SHOP, "ingest", groups=["everyone", "hr"], jti="r-1"))
    assert found.scope == Scope(UUID(SHOP), ("everyone", "hr"))
    assert (found.purpose, found.request_id) == ("ingest", "r-1")


@pytest.mark.parametrize("changed", [
    {"exp": now(-60), "iat": now(-120)},  # expired
    {"iat": now(120), "exp": now(180)},  # not valid yet
    {"exp": now(3600)},  # lives an hour
    {"exp": None}, {"iat": None}, {"jti": None}, {"aud": None}, {"iss": None},
    {"aud": "widget"}, {"iss": "someone-else"},  # one of our tokens, for something else
    {"purpose": "admin"}, {"purpose": None}, {"purpose": ["answer"]},
    {"wid": None}, {"wid": ""}, {"wid": "northwind"}, {"wid": 7}, {"wid": [SHOP, OTHER]},
    {"groups": None}, {"groups": []}, {"groups": "everyone"}, {"groups": ["%"]},
    {"groups": [1]}, {"groups": ["g"] * 51},
    {"jti": "x\nfake log line"}, {"jti": "x" * 65},
], ids=str)
def test_a_pass_with_one_wrong_claim_is_refused(changed):
    with pytest.raises(InvalidPass):
        READER.read(sign_pass(PRIVATE, SHOP, **changed))


def tampered(token: str) -> str:
    """The same signature under another workspace."""
    head, body, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(body + "=="))
    claims["wid"] = OTHER
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"{head}.{body}.{signature}"


def forged() -> dict[str, str]:
    good = sign_pass(PRIVATE, SHOP)
    claims = jwt.decode(good, options={"verify_signature": False})  # anyone can read one
    public = PUBLIC.split(":")[1]
    return {
        "signed by a stranger": sign_pass(STRANGER, SHOP),
        "another workspace, old signature": tampered(good),
        "no signature": jwt.encode(claims, None, "none", headers={"kid": "k1"}),
        "the public key used as a secret": jwt.encode(claims, public, "HS256",
                                                      headers={"kid": "k1"}),
        "an unknown key id": jwt.encode(claims, "x" * 40, "HS256", headers={"kid": "k9"}),
        "no key id": jwt.encode(claims, "x" * 40, "HS256"),
        "a list as key id": "eyJhbGciOiJFZERTQSIsImtpZCI6WyJrMSJdfQ.e30.AA",
        "cut short": good[:-4],
        "not a token": "not-a-token",
        "empty": "",
    }


@pytest.mark.parametrize("how", list(forged()))
def test_a_forged_pass_is_refused(how):
    with pytest.raises(InvalidPass):
        READER.read(forged()[how])


def test_two_keys_work_while_one_replaces_the_other():
    newer, newer_public = make_keys("k2")
    both = PassReader(public_keys(f"{PUBLIC}, {newer_public}"))
    assert both.read(sign_pass(PRIVATE, SHOP)) and both.read(sign_pass(newer, SHOP))
    with pytest.raises(InvalidPass):  # the old one was taken away
        PassReader(public_keys(newer_public)).read(sign_pass(PRIVATE, SHOP))


@pytest.mark.parametrize("value", ["", " , ", "k1", "k1:", "k1:abc", ":" + PUBLIC.split(":")[1],
                                   "k1:not base64!", PRIVATE])
def test_a_bad_key_setting_stops_the_server(value):
    """A private key pasted by mistake is refused too: this service must never hold one."""
    with pytest.raises(ValueError, match="RAG_PUBLIC_KEYS") as error:
        public_keys(value)
    assert PRIVATE.split(":")[1] not in str(error.value)


def test_the_website_s_own_signer_makes_passes_we_accept(tmp_path):
    """packages/rag/src/pass.ts, run for real: both sides must agree on every claim."""
    node, folder = shutil.which("node"), ROOT.parent / "packages" / "rag"
    if not os.environ.get("CI") and (
            node is None or not (folder / "node_modules" / "jose").exists()):
        pytest.skip("needs Node and `pnpm install`")
    script = ("import { signRagPass } from './src/pass.ts';"
              f"console.log(await signRagPass({{ workspaceId: '{SHOP}', purpose: 'suggest', "
              "requestId: 'req-7' }));"
              f"console.log(await signRagPass({{ workspaceId: '{SHOP}', purpose: 'answer', "
              "groups: ['everyone', 'hr'] }));")
    run = subprocess.run([node, "--no-warnings", "--input-type=module", "-e", script], cwd=folder,
                         env=os.environ | {"RAG_SIGNING_KEY": PRIVATE}, capture_output=True,
                         text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    first, second = (READER.read(line) for line in run.stdout.split())
    assert (first.scope, first.purpose, first.request_id) == (
        Scope(UUID(SHOP)), "suggest", "req-7")
    assert second.scope.groups == ("everyone", "hr") and len(second.request_id) == 36
    claims = jwt.decode(run.stdout.split()[0], options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == 60


# ---------------------------------------------------------------
# A search needs a scope
# ---------------------------------------------------------------
def test_there_is_no_scope_without_a_workspace():
    for bad in (None, "", SHOP, 1):
        with pytest.raises(TypeError):
            Scope(bad)
    with pytest.raises(ValueError):
        Scope(UUID(SHOP), ())


@pytest.mark.parametrize("scope", [None, SHOP, {"workspace_id": SHOP}])
def test_a_search_without_a_scope_is_refused(scope):
    with pytest.raises(PermissionError):
        retriever_for(MemoryStore()).invoke("returns", scope=scope)
    with pytest.raises(PermissionError):
        retriever_for(MemoryStore()).invoke("returns")


def test_the_graph_cannot_search_without_a_scope_either(settings):
    graph = build_graph(retriever_for(MemoryStore()),
                        ScriptedLLM(replies=[understood_json("Can I return this?")]), settings)
    with pytest.raises(PermissionError):
        run_graph(graph, "Can I return this?")


# ---------------------------------------------------------------
# The API, end to end
# ---------------------------------------------------------------
@pytest.fixture
def api(settings):
    """Two shops, each with a file of the SAME name, and one file only `hr` may read. Yields
    (client, store, {name: source id})."""
    store, ids, disk = MemoryStore(), {}, {
        "shop.md": b"# Returns\n\nReturns are accepted for 30 days.",
        "hr.md": b"# Returns\n\nReturns by staff are accepted for 60 days.",
        "other.md": b"# Returns\n\nReturns are accepted for 90 days."}

    class Disk:
        def read(self, key, max_bytes):
            return StoredFile(disk[key.split("/")[-1]], None)

    llm = RuleLLM(rules=[("You sort the latest message", understood_json("How long are returns?")),
                         ("You check search results", choice_json(1, 2, 3)),
                         ("for 90 days", answer_json("90 days.", (1, "Returns")))],
                  default=answer_json("30 days.", (1, "Returns")))
    services = assemble(settings, llm, KeywordEmbeddings(), store, Disk(), READER)
    with TestClient(create_app(services), raise_server_exceptions=False) as client:
        for name, workspace, group in [("shop", SHOP, "everyone"), ("hr", SHOP, "hr"),
                                       ("other", OTHER, "everyone")]:
            ids[name] = store.add_source(UUID(workspace), "policy.md", group=group,
                                         storage_key=f"{workspace}/{name}.md")
            done = client.post("/v1/ingest", headers=bearer(workspace, "ingest"),
                               json={"source_id": str(ids[name])})
            assert done.json()["status"] == "ready", done.text
        yield client, store, ids


def bearer(workspace: str, purpose: str = "answer", key: str = PRIVATE, **changed) -> dict:
    return {"Authorization": f"Bearer {sign_pass(key, workspace, purpose, **changed)}"}


def ask(message: str) -> dict:
    return {"message": message, "agent_name": "Ava", "business_name": "Shop"}


def found(client, headers, ids) -> set[str]:
    """The names of the files whose passages the answer could use."""
    response = client.post("/v1/answer", headers=headers, json=ask("How long are returns?"))
    assert response.status_code == 200, response.text
    done = json.loads(response.text.strip().rsplit("data: ", 1)[1])
    names = {str(source): name for name, source in ids.items()}
    return {names[p["source_id"]] for p in done["passages"]}


ROUTES = [("/v1/answer", ask("returns")), ("/v1/ingest", {"source_id": str(uuid4())})]


@pytest.mark.parametrize(("path", "body"), ROUTES)
def test_nothing_without_a_valid_pass(api, path, body):
    client, _, _ = api
    refused = {"no_pass": [{}, {"X-API-Key": "s3cret"}, {"Authorization": "Basic YTpi"}],
               "invalid_pass": [{"Authorization": f"Bearer {t}"} for t in forged().values() if t]}
    for code, headers in ((c, h) for c, hs in refused.items() for h in hs):
        response = client.post(path, headers=headers, json=body)
        assert (response.status_code, response.json()["error"]["code"]) == (401, code), headers


def test_a_refusal_does_not_say_what_was_wrong(api):
    client, _, _ = api
    answers = {client.post("/v1/answer", headers={"Authorization": f"Bearer {token}"},
                           json=ask("x")).json()["error"]["message"]
               for token in (forged()["signed by a stranger"], "junk",
                             sign_pass(PRIVATE, SHOP, exp=now(-60), iat=now(-120)))}
    assert answers == {"This pass is not valid."}


@pytest.mark.parametrize(("path", "body", "wrong"), [
    (path, body, wrong) for path, body in ROUTES for wrong in ("answer", "suggest", "ingest")
    if wrong != ("ingest" if path == "/v1/ingest" else "answer")])
def test_a_pass_works_only_for_its_own_purpose(api, path, body, wrong):
    client, _, _ = api
    response = client.post(path, headers=bearer(SHOP, wrong), json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (403, "wrong_purpose")


def test_each_workspace_and_group_finds_only_its_own(api):
    client, _, ids = api
    assert found(client, bearer(SHOP), ids) == {"shop"}
    assert found(client, bearer(OTHER), ids) == {"other"}
    assert found(client, bearer(SHOP, groups=["everyone", "hr"]), ids) == {"shop", "hr"}
    assert found(client, bearer(str(uuid4())), ids) == set()


def test_the_answer_comes_from_the_workspace_too(api):
    client, _, _ = api
    said = {name: client.post("/v1/answer", headers=bearer(workspace), json=ask("returns")).text
            for name, workspace in (("shop", SHOP), ("other", OTHER))}
    assert "30 days" in said["shop"] and "90 days" not in said["shop"]
    assert "90 days" in said["other"] and "30 days" not in said["other"]


@pytest.mark.parametrize("extra", [
    {"workspace_id": OTHER}, {"wid": OTHER}, {"scope": {"workspace_id": OTHER}},
    {"groups": ["hr"]}, {"filters": {"tenant": [OTHER]}}])
def test_a_request_cannot_choose_its_own_workspace(api, extra):
    """It is refused, not ignored: whoever sends it learns that at once."""
    client, _, ids = api
    for path, purpose, body in [("/v1/answer", "answer", ask("returns")),
                                ("/v1/ingest", "ingest", {"source_id": str(ids["shop"])})]:
        response = client.post(path, headers=bearer(SHOP, purpose), json={**body, **extra})
        assert response.status_code == 422, path


def test_another_workspace_s_source_cannot_be_indexed(api):
    client, store, ids = api
    before = store.sources[ids["shop"]].revision
    response = client.post("/v1/ingest", headers=bearer(OTHER, "ingest"),
                           json={"source_id": str(ids["shop"])})
    assert (response.status_code, response.json()["error"]["code"]) == (404, "source_not_found")
    assert store.sources[ids["shop"]].revision == before  # untouched


def test_only_health_is_open(api):
    client, _, _ = api
    assert client.get("/health").status_code == 200
    for path in ("/docs", "/redoc", "/openapi.json", "/me", "/auth/token", "/metrics"):
        assert client.get(path).status_code == 404, path


def test_the_service_holds_no_private_key():
    assert all(isinstance(key, Ed25519PublicKey) for key in READER.keys.values())
