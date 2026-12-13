import pytest
from pydantic import BaseModel

from app import llm
from app.config import get_settings


class Out(BaseModel):
    title: str


def test_missing_gemini_key_gives_turkish_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    llm._gemini_client.cache_clear()
    with pytest.raises(llm.LLMError, match="GEMINI_API_KEY"):
        llm.parse("x", Out, system="s")
    get_settings.cache_clear()


def test_gemini_response_is_parsed(monkeypatch):
    class Resp:
        parsed = None
        text = '{"title": "Türev"}'

    class Models:
        def generate_content(self, **kw):
            assert kw["config"].response_schema is Out
            assert kw["config"].response_mime_type == "application/json"
            return Resp()

    class Client:
        models = Models()

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    get_settings.cache_clear()
    monkeypatch.setattr(llm, "_gemini_client", lambda: Client())
    assert llm.parse("x", Out, system="s") == Out(title="Türev")
    get_settings.cache_clear()


def test_unknown_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "baska")
    get_settings.cache_clear()
    with pytest.raises(llm.LLMError, match="LLM_PROVIDER"):
        llm.parse("x", Out, system="s")
    get_settings.cache_clear()
