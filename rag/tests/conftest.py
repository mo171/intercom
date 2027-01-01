"""
Shared test setup. Tests run offline and free; those marked `db` need the development database:

    uv run pytest          everything else
    uv run pytest --db     the store on real Postgres, too

Without the flag they are SKIPPED. With it, a missing database FAILS: a test you asked for must
not quietly skip itself. Whether the real model answers well is not a test but an evaluation:
evals/run.py.

Unit tests may not use the network: `no_network` turns any connection outside this
machine into an error, so "offline" is checked, not just promised.
"""

import socket

import pytest

from app.config import Settings
from tests.fakes import NetworkBlocked


def pytest_addoption(parser):
    parser.addoption("--db", action="store_true",
                     help="also run the tests on the development database")


def pytest_collection_modifyitems(config, items):
    for item in items:
        if item.get_closest_marker("db") and not config.getoption("db"):
            item.add_marker(pytest.mark.skip(
                reason="run with --db: uses the development database (packages/db/.env and .env)"))


# ---------------------------------------------------------------
# No network in unit tests
# ---------------------------------------------------------------
LOCAL = {"127.0.0.1", "::1", "localhost"}  # this machine: asyncio uses it on Windows


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    if request.node.get_closest_marker("db"):
        return  # these talk to the real database on purpose
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex

    def check(address):
        host = address[0] if isinstance(address, tuple) else None  # None: a Unix socket
        if host is not None and host not in LOCAL:
            raise NetworkBlocked(f"a unit test tried to connect to {address}. Use a fake "
                                 "(tests/fakes.py)")

    def guarded(sock, address):
        check(address)
        return connect(sock, address)

    def guarded_ex(sock, address):
        check(address)
        return connect_ex(sock, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_ex)


# ---------------------------------------------------------------
# Settings
# ---------------------------------------------------------------
@pytest.fixture
def settings() -> Settings:
    """Settings for tests: a dummy key, and never your real .env file.

    No picture descriptions (tests/test_multimodal.py passes a fake describer)."""
    return Settings(_env_file=None, gemini_api_key="sk-test-not-a-real-key",
                    image_descriptions="off",
                    isolate_parsing=False)  # a process per file is slow: tests/test_files.py
