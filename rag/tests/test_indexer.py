"""From a source to its passages: files from the bucket and pasted text, what is embedded
again, and what the owner is told when it fails."""

from uuid import UUID, uuid4

import httpx
import pytest

from app.config import ROOT
from app.ingestion.indexer import (
    BUSY,
    MISSING,
    NO_TEXT,
    UNREADABLE,
    Indexer,
    SourceNotFound,
    safe_name,
)
from app.ingestion.pipeline import index_version, model_version
from app.store import Scope
from app.store.files import FileMissing, FileTooLarge, StoredFile
from app.store.memory import MemoryStore
from tests.fakes import KeywordEmbeddings, provider_error

SHOP = UUID("0190a000-0000-7000-8000-000000000001")
POLICY = """# Travel policy

## Hotels

Hotels up to {hotel} euros a night are approved without asking.

## Trains

Second class for trips under four hours.
"""


class FakeFiles:
    """A bucket: name → bytes, or an error to raise."""

    def __init__(self, **files):
        self.files = files

    def read(self, key: str, max_bytes: int) -> StoredFile:
        found = self.files.get(key.rsplit("/", 1)[-1].split(".")[0])
        if isinstance(found, Exception):
            raise found
        if found is None:
            raise FileMissing(key)
        if len(found) > max_bytes:
            raise FileTooLarge(key)
        return StoredFile(found, '"etag-1"')


class CountingEmbeddings(KeywordEmbeddings):
    def __init__(self):
        super().__init__()
        self.embedded: list[str] = []

    def embed_documents(self, texts):
        self.embedded += texts
        return super().embed_documents(texts)


@pytest.fixture
def make(settings):
    """(indexer, store, files, embeddings) and a way to add a source."""
    class World:
        store, files, embeddings = MemoryStore(), FakeFiles(), CountingEmbeddings()
        indexer = Indexer(store, files, embeddings, settings)

        def file(self, content, name="travel.md", key="f") -> UUID:
            self.files.files[key] = content
            suffix = name.rsplit(".", 1)[-1]
            return self.store.add_source(SHOP, name,
                                         storage_key=f"workspaces/{SHOP}/{key}.{suffix}")

        def index(self, source: UUID):
            return self.indexer.index(SHOP, source)

        def find(self, question: str) -> list[str]:
            return [d.page_content for d in self.store.search(
                Scope(SHOP), question, self.embeddings.embed_query(question), 10)]

    return World()


def policy(hotel: int) -> bytes:
    return POLICY.format(hotel=hotel).encode()


def test_a_file_is_read_split_and_found_under_its_own_name(make):
    source = make.file(policy(150))
    result = make.index(source)
    assert (result.status, result.chunks, result.embedded, result.error) == ("ready", 2, 2, None)
    row = make.store.sources[source]
    assert row.etag == '"etag-1"'
    assert {d.metadata["source"] for d in row.chunks} == {"travel.md"}  # not the storage key
    assert {d.metadata["section"] for d in row.chunks} == {"Hotels", "Trains"}
    assert make.embeddings.embedded[0].startswith("Hotels\n")  # the heading is embedded too


def test_an_edit_embeds_only_what_changed_and_the_old_text_is_gone(make):
    source = make.file(policy(150))
    make.index(source)
    make.files.files["f"] = policy(180)
    again = make.index(source)
    assert (again.chunks, again.embedded) == (2, 1)
    found = " ".join(make.find("hotel euros night"))
    assert "180 euros" in found and "150 euros" not in found

    assert make.index(source).embedded == 0  # nothing changed: no model call at all


def test_pasted_text_is_indexed_with_its_title(make):
    source = make.store.add_source(SHOP, "Opening hours", kind="text", text="Weekdays, 9 to 5.")
    assert make.index(source).chunks == 1
    assert "Weekdays, 9 to 5." in make.find("opening hours")[0]


def test_every_sample_file_is_indexed(make):
    for path in sorted((ROOT / "data" / "sample").iterdir()):
        source = make.file(path.read_bytes(), path.name, key=path.stem)
        assert make.index(source).status == "ready", path.name
    assert "Torstraße 88" in " ".join(make.find("Which office is at Torstraße 88?")[:4])


def test_a_page_number_survives(make):
    report = ROOT / "data" / "sample" / "northwind_annual_report_2026.pdf"
    source = make.file(report.read_bytes(), report.name)
    make.index(source)
    chunks = make.store.sources[source].chunks
    assert chunks[0].metadata["page"] == 0  # page 1, as source_label counts
    assert "table" in {d.metadata["content_type"] for d in chunks}


@pytest.mark.parametrize(("name", "content", "reason"), [
    ("a.md", b"  \n ", NO_TEXT),
    ("a.pdf", b"%PDF-1.7 this is not really a PDF", UNREADABLE),
    ("a.docx", b"not a zip", UNREADABLE),
    ("a.key", b"x", "This file type isn't supported."),
    ("a.xls", b"x", "This is an old file format. Save it as .xlsx and upload it again."),
    ("a.md", None, MISSING),
    ("a.md", b"x" * (10 * 1024 * 1024 + 1), "This file is larger than 10 MB. Upload a smaller "
                                            "file."),
])
def test_a_bad_source_says_why_and_is_not_worth_another_try(make, name, content, reason):
    source = make.file(content, name)
    result = make.index(source)
    assert (result.status, result.error, result.retry) == ("failed", reason, False)
    row = make.store.sources[source]
    assert (row.status, row.error) == ("failed", reason)


@pytest.mark.parametrize("error", [
    provider_error(429, "RESOURCE_EXHAUSTED"), httpx.ConnectError("refused"),
    RuntimeError("password=hunter2")])
def test_a_passing_problem_can_be_tried_again_and_leaks_nothing(make, error):
    source = make.file(policy(150))
    make.index(source)
    make.files.files["f"] = policy(180)

    def broken(texts):
        raise error

    make.embeddings.embed_documents = broken
    result = make.index(source)
    assert (result.status, result.error, result.retry) == ("failed", BUSY, True)
    assert "150 euros" in " ".join(make.find("hotel euros"))  # the earlier version still answers


def test_a_newer_upload_wins(make):
    source = make.file(policy(150))
    embed = make.embeddings.embed_documents

    def slow(texts):  # while this run embeds, another one claims the source
        make.store.claim(SHOP, source)
        return embed(texts)

    make.embeddings.embed_documents = slow
    result = make.index(source)
    assert (result.status, result.error, result.retry) == ("replaced", None, False)
    assert make.store.sources[source].chunks == []


def test_another_workspace_s_source_does_not_exist(make):
    source = make.file(policy(150))
    with pytest.raises(SourceNotFound):
        make.indexer.index(uuid4(), source)
    assert make.store.sources[source].status == "uploaded"


@pytest.mark.parametrize("name", ["../../etc/passwd", "a/b\\c.md", "x" * 300, "", "  .", "नियम"])
def test_a_file_name_can_never_leave_the_temporary_folder(name):
    safe = safe_name(name, ".md")
    assert safe.endswith(".md") and len(safe) < 100
    assert not set(safe) & set("/\\:") and not safe.startswith("..")


def test_the_index_version_changes_with_the_settings_and_the_model(settings):
    version = index_version(settings)
    assert version.startswith(model_version(settings) + "/") and version.count("/") == 1
    assert index_version(settings.model_copy(update={"chunk_size": 500})) != version
    assert index_version(settings.model_copy(update={"top_k": 9})) == version  # not about chunks
    other = settings.model_copy(update={"embedding_dimensions": 768})
    assert model_version(other) != model_version(settings)


def test_the_next_try_goes_on_where_the_last_one_stopped(make):
    """The free tier counts every passage: starting over would use up the day's share."""
    class Runs(CountingEmbeddings):
        left = 2  # batches until the provider says no

        def embed_documents(self, texts):
            if self.left == 0:
                raise provider_error(429, "RESOURCE_EXHAUSTED")
            self.left -= 1
            return super().embed_documents(texts)

    make.indexer.embeddings = embeddings = Runs()
    source = make.file("\n\n".join(f"## Rule {n}\n\nRule number {n}." for n in range(50)).encode())
    first = make.index(source)
    assert (first.status, first.retry, len(embeddings.embedded)) == ("failed", True, 40)
    embeddings.left = 5
    assert (make.index(source).status, len(embeddings.embedded)) == ("ready", 50)
    assert make.indexer.unfinished == {}


def test_what_was_left_out_is_written_on_the_source(make):
    make.indexer.settings = make.indexer.settings.model_copy(
        update={"max_table_rows": 3, "max_passages": 2})
    table = make.file(b"name,price\n" + b"".join(b"a%d,%d\n" % (n, n) for n in range(9)), "p.csv")
    assert make.index(table).notes == ("Only the first 3 rows of p were read.",)
    assert make.store.sources[table].notes == ("Only the first 3 rows of p were read.",)
    long = make.file(b"\n\n".join(b"## H%d\n\ntext" % n for n in range(5)), "long.md", key="g")
    result = make.index(long)
    assert result.chunks == 2 and "only its first 2 passages" in result.notes[0]


def test_a_row_that_points_at_another_workspace_s_file_is_not_read(make):
    make.files.files["f"] = policy(150)
    source = make.store.add_source(SHOP, "a.md", storage_key=f"workspaces/{UUID(int=9)}/f.md")
    assert make.index(source).error == MISSING
