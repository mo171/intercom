"""Two promises every other test relies on: no internet, and no silent extra model calls."""

import socket

import httpx
import pytest

from tests.fakes import NetworkBlocked, OutOfReplies, ScriptedLLM


def test_running_out_of_replies_fails_and_says_what_was_asked():
    llm = ScriptedLLM(replies=["only one"])
    llm.invoke("hello")
    with pytest.raises(OutOfReplies, match="(?s)call 2.*one more question"):
        llm.invoke("one more question")


def test_unit_tests_cannot_reach_another_machine():
    with pytest.raises(NetworkBlocked, match="tests/fakes.py"):
        socket.create_connection(("203.0.113.7", 443), timeout=1)  # a documentation address
    with pytest.raises(NetworkBlocked):
        httpx.get("http://203.0.113.7/", timeout=1)
