"""
Shared test setup. Section 13 organises the tests in three layers:

    layer          folder              runs                          needs
    unit           tests/*.py          always (pytest)               nothing: offline, free
    live           tests/live/         pytest --live                 GEMINI_API_KEY (free quota)

The folder decides the layer (pytest_collection_modifyitems below), so a test can't
forget its marker. Without the flag a layer is SKIPPED, with a reason that says how
to run it. With the flag, a missing service FAILS: a test you asked for must not quietly
skip itself.

Unit tests may not use the network: `no_network` turns any connection outside this
machine into an error, so "offline" is checked, not just promised.
"""

import os
import socket
from pathlib import Path

import pytest

from app.config import Settings
from tests.fakes import NetworkBlocked

TESTS = Path(__file__).parent
LAYERS = {"live": "calls Gemini (needs GEMINI_API_KEY, uses the free daily quota)"}


def pytest_addoption(parser):
    for layer, why in LAYERS.items():
        parser.addoption(f"--{layer}", action="store_true", help=f"also run tests that {why}")
    parser.addoption("--update-snapshots", action="store_true",
                     help="rewrite tests/snapshots/ from the current code (review the diff!)")


def pytest_collection_modifyitems(config, items):
    for item in items:
        for layer, why in LAYERS.items():
            if layer in Path(item.path).relative_to(TESTS).parts:
                item.add_marker(getattr(pytest.mark, layer))
            if item.get_closest_marker(layer) and not config.getoption(layer):
                item.add_marker(pytest.mark.skip(reason=f"run with --{layer}: it {why}"))


# ---------------------------------------------------------------
# No network in unit tests
# ---------------------------------------------------------------
LOCAL = {"127.0.0.1", "::1", "localhost"}  # this machine: asyncio uses it on Windows


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    if any(request.node.get_closest_marker(layer) for layer in LAYERS):
        return  # live tests talk to the real service on purpose
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex

    def check(address):
        host = address[0] if isinstance(address, tuple) else None  # None: a Unix socket
        if host is not None and host not in LOCAL:
            raise NetworkBlocked(f"a unit test tried to connect to {address}. Use a fake "
                                 "(tests/fakes.py), or move the test to tests/live/")

    def guarded(sock, address):
        check(address)
        return connect(sock, address)

    def guarded_ex(sock, address):
        check(address)
        return connect_ex(sock, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_ex)


@pytest.fixture(autouse=True)
def no_disk_index(monkeypatch):
    """Tests never read or write storage/index.db."""
    monkeypatch.setenv("INDEX_DB", ":memory:")


# ---------------------------------------------------------------
# Settings and snapshots
# ---------------------------------------------------------------
@pytest.fixture
def settings() -> Settings:
    """Settings for tests: a dummy key, and never your real .env file.

    No passage grading (it adds a reply to every script; tests/test_graph.py covers it) and
    no picture descriptions (tests/test_multimodal.py passes a fake describer)."""
    return Settings(_env_file=None, gemini_api_key="sk-test-not-a-real-key",
                    grade_documents=False, image_descriptions="off")


@pytest.fixture
def snapshot(request):
    """Compare text with tests/snapshots/<name>.txt: snapshot("rag_answer", text).

    The first time (or with --update-snapshots) the file is written and the test fails,
    so a new snapshot is always looked at before it is committed."""
    update = request.config.getoption("update_snapshots")

    def check(name: str, text: str) -> None:
        path = TESTS / "snapshots" / f"{name}.txt"
        if update or not path.exists():
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            if not update:
                pytest.fail(f"new snapshot {path.name} written: review it, then rerun")
            return
        expected = path.read_text(encoding="utf-8")
        assert text == expected, (f"{path.name} changed. If the change is intended: "
                                  "pytest --update-snapshots, then review `git diff`")

    return check


@pytest.fixture(scope="session")
def gemini_key() -> str:
    """The real key, for live tests only (read from the environment or .env)."""
    configured = Settings().gemini_api_key
    key = os.environ.get("GEMINI_API_KEY") or (configured.get_secret_value() if configured else "")
    if not key or key.startswith("sk-test"):
        pytest.fail("live tests need GEMINI_API_KEY (in the environment or .env)")
    return key
