"""Incremental indexing, job statuses and failures. Offline: an in-memory store, and fake
embeddings that count their calls."""

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import FakeListChatModel
from langchain_core.vectorstores import InMemoryVectorStore

from app.api.main import create_app
from app.api.services import build_services
from app.ingestion.index import DocumentIndex, delete_file, index_file, settings_key
from app.ingestion.pipeline import ingest
from app.workers import Ingestor, MemoryJobStore
from tests.fakes import provider_error

POLICY = """# Travel policy

## Hotels

Hotels up to {hotel} euros a night are approved without asking.

## Trains

Second class for trips under four hours. First class needs a manager's approval.

## Meals

Meals are paid up to 40 euros a day, with receipts.
"""


class CountingEmbeddings(DeterministicFakeEmbedding):
    """Fake vectors, and how many texts were embedded: a model call costs money."""

    embedded: int = 0

    def embed_documents(self, texts):
        self.embedded += len(texts)
        return super().embed_documents(texts)


class FailingEmbeddings(DeterministicFakeEmbedding):
    """The embedding API can't be reached: a transient error."""

    def embed_documents(self, texts):
        raise httpx.ConnectError("the embedding API could not be reached")


@pytest.fixture
def chunked(settings):
    """Small markdown chunks: one per section of POLICY."""
    return settings.model_copy(update={"chunk_strategy": "markdown", "chunk_size": 200,
                                       "chunk_overlap": 0, "contextual_chunks": "off"})


@pytest.fixture
def store():
    return InMemoryVectorStore(CountingEmbeddings(size=16))


def write_policy(folder, hotel=150, name="travel_policy.md"):
    path = folder / name
    path.write_text(POLICY.format(hotel=hotel), encoding="utf-8")
    return path


def texts(store) -> list[str]:
    return [record["text"] for record in store.store.values()]


# ---------------------------------------------------------------
# The index: added · unchanged · updated · deleted · stale
# ---------------------------------------------------------------
def test_an_unchanged_file_is_skipped_without_a_model_call(chunked, store, tmp_path):
    index, path = DocumentIndex(), write_policy(tmp_path)
    first = index_file(path, store, chunked, index)
    assert (first.action, first.added, first.removed) == ("added", first.chunks, 0)
    assert first.chunks >= 3
    calls = store.embedding.embedded

    again = index_file(path, store, chunked, index)
    assert (again.action, again.added, again.chunks) == ("unchanged", 0, first.chunks)
    assert store.embedding.embedded == calls  # nothing was embedded again
    assert len(store.store) == first.chunks


def test_a_changed_file_replaces_only_its_changed_chunk(chunked, store, tmp_path):
    """The Section 17 bug: before, both "150 euros" and "180 euros" were stored."""
    index = DocumentIndex()
    first = index_file(write_policy(tmp_path, 150), store, chunked, index)
    calls = store.embedding.embedded

    second = index_file(write_policy(tmp_path, 180), store, chunked, index)
    assert (second.action, second.added, second.removed) == ("updated", 1, 1)
    assert store.embedding.embedded == calls + 1  # one chunk embedded, not all of them
    assert len(store.store) == first.chunks
    stored = " ".join(texts(store))
    assert "180 euros" in stored and "150 euros" not in stored


def test_chunks_stored_before_the_index_are_replaced_not_duplicated(chunked, store, tmp_path):
    """Ingested with Section 16's `ingest` (no index record): the first index_file
    removes those chunks by metadata, then stores the new ones."""
    ingest(write_policy(tmp_path, 150), store, chunked)
    old = len(store.store)
    result = index_file(write_policy(tmp_path, 180), store, chunked, DocumentIndex())
    assert result.action == "added" and len(store.store) == old
    assert "150 euros" not in " ".join(texts(store))


def test_deleting_a_document_removes_its_chunks_and_its_record(chunked, store, tmp_path):
    index = DocumentIndex()
    index_file(write_policy(tmp_path), store, chunked, index)
    other = index_file(write_policy(tmp_path, name="other.md"), store, chunked, index)
    removed = delete_file("travel_policy.md", store, index, chunked.default_tenant)
    assert removed == other.chunks  # the same text: as many chunks
    assert {r["metadata"]["source"] for r in store.store.values()} == {"other.md"}
    assert index.get(chunked.default_tenant, "travel_policy.md") is None


def test_new_chunk_settings_make_every_file_stale(chunked, store, tmp_path):
    index, path = DocumentIndex(), write_policy(tmp_path)
    index_file(path, store, chunked, index)
    assert index.stale(chunked) == []

    bigger = chunked.model_copy(update={"chunk_size": 2000})
    assert settings_key(bigger) != settings_key(chunked)
    assert [r.source for r in index.stale(bigger)] == ["travel_policy.md"]
    calls = store.embedding.embedded
    result = index_file(path, store, bigger, index)  # same bytes, other settings
    assert result.action == "updated" and result.added == result.chunks  # all again
    assert store.embedding.embedded == calls + result.chunks
    assert len(store.store) == result.chunks  # stored once: same ids, new vectors
    assert index.stale(bigger) == []


def test_the_index_is_per_tenant(chunked, store, tmp_path):
    index, path = DocumentIndex(), write_policy(tmp_path)
    index_file(path, store, chunked, index, tenant="northwind")
    other = index_file(path, store, chunked, index, tenant="bramblewood")
    assert other.action == "added"  # same file, another company: its own chunks
    delete_file("travel_policy.md", store, index, "bramblewood")
    assert {r["metadata"]["tenant"] for r in store.store.values()} == {"northwind"}


# ---------------------------------------------------------------
# Job statuses
# ---------------------------------------------------------------
def test_a_jobs_status_comes_from_its_files():
    jobs = MemoryJobStore()
    job = jobs.create("j1", ["a.md", "b.md"], "northwind")
    assert job.status == "queued" and [f.status for f in job.files] == ["queued", "queued"]
    jobs.update("j1", 0, status="running")
    assert jobs.get("j1")[0].status == "running"
    jobs.update("j1", 0, status="done", chunks=3, action="added", added=3, removed=0)
    jobs.update("j1", 1, status="failed", error="Could not read or store this file.")
    job, tenant = jobs.get("j1")
    assert (job.status, job.chunks, tenant) == ("done", 3, "northwind")  # one file made it
    assert job.files[1].error and job.files[0].action == "added"
    assert jobs.get("nope") is None


# ---------------------------------------------------------------
# Failures
# ---------------------------------------------------------------
def test_a_provider_that_is_down_fails_the_file_with_a_reason(chunked, tmp_path):
    jobs, path = MemoryJobStore(), write_policy(tmp_path)
    jobs.create("j1", [path.name], "northwind")
    Ingestor(InMemoryVectorStore(FailingEmbeddings(size=16)), chunked, jobs,
             DocumentIndex()).run_file("j1", 0, path, "northwind", "everyone")
    job = jobs.get("j1")[0]
    assert job.status == "failed" and "could not be reached" in job.files[0].error


def test_a_broken_file_fails_alone(chunked, store, tmp_path):
    jobs, good = MemoryJobStore(), write_policy(tmp_path)
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.7 this is not really a PDF")
    ingestor = Ingestor(store, chunked, jobs, DocumentIndex())
    jobs.create("j1", [broken.name, good.name], "northwind")
    for n, path in enumerate([broken, good]):
        ingestor.run_file("j1", n, path, "northwind", "everyone")
    job = jobs.get("j1")[0]
    assert [f.status for f in job.files] == ["failed", "done"] and job.status == "done"


def test_errors_are_transient_through_their_causes():
    from app.workers.tasks import is_transient

    request = httpx.Request("POST", "http://localhost:6333/collections")
    down = httpx.ConnectError("refused", request=request)
    try:
        try:
            raise down
        except httpx.ConnectError as error:
            raise RuntimeError("the vector store could not be reached") from error
    except RuntimeError as wrapped:
        assert is_transient(wrapped)  # wrapped, but caused by a network error
    assert is_transient(provider_error(429, "RESOURCE_EXHAUSTED"))
    assert not is_transient(ValueError("not a PDF"))


# ---------------------------------------------------------------
# The API
# ---------------------------------------------------------------
def test_the_api_skips_an_unchanged_file_and_deletes_one_document(chunked, tmp_path):
    settings = chunked.model_copy(update={"upload_dir": str(tmp_path / "uploads")})
    store = InMemoryVectorStore(CountingEmbeddings(size=16))
    services = build_services(settings, llm=FakeListChatModel(responses=["x"]),
                              vector_store=store)
    with TestClient(create_app(services)) as client:
        body = POLICY.format(hotel=150).encode()
        job = client.post("/documents", files=[("files", ("travel.md", body, "text/markdown")),
                                               ("files", ("other.md", body, "text/markdown"))])
        assert client.get(f"/jobs/{job.json()['id']}").json()["status"] == "done"

        again = client.post("/documents", files=[("files", ("travel.md", body, "text/markdown"))])
        assert client.get(f"/jobs/{again.json()['id']}").json()["files"][0]["action"] == \
            "unchanged"

        assert client.delete("/documents/travel.md").status_code == 204
        sources = [d["source"] for d in client.get("/documents").json()["documents"]]
        assert sources == ["other.md"]
        response = client.delete("/documents/travel.md")
        assert (response.status_code, response.json()["error"]["code"]) == \
            (404, "document_not_found")
