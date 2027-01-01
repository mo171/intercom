import pytest
from pydantic import ValidationError

from app.config import Settings


def test_environment_variables_override_defaults(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("TEMPERATURE", "0.5")
    settings = Settings(_env_file=None)
    assert settings.llm_model == "gemini-3.5-flash-lite"
    assert settings.temperature == 0.5


def test_bad_values_fail_early(monkeypatch):
    monkeypatch.setenv("TEMPERATURE", "very hot")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_api_key_is_hidden_when_printed(settings):
    assert "sk-test" not in str(settings)
    assert "sk-test" not in repr(settings.gemini_api_key)


@pytest.mark.parametrize("url", ["https://phoenix.example.com", "http://10.0.0.5:6006",
                                 "http://localhost.example.com:6006", "localhost:6006"])
def test_chats_are_never_recorded_on_another_computer(url):
    with pytest.raises(ValidationError, match="PHOENIX_URL"):
        Settings(_env_file=None, phoenix_url=url)


def test_chats_are_not_recorded_unless_asked_for():
    assert Settings(_env_file=None).phoenix_url == ""
    assert Settings(_env_file=None, phoenix_url="http://localhost:6006").phoenix_url
