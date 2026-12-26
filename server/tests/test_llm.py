import pytest
from google.genai import errors
from pydantic import BaseModel

from app import llm
from app.config import get_settings


class Out(BaseModel):
    title: str


class Resp:
    parsed = None
    text = '{"title": "Türev"}'


def _quota(message="quota"):
    return errors.ClientError(429, {"error": {"code": 429, "message": message, "status": "RESOURCE_EXHAUSTED"}})


@pytest.fixture
def models(monkeypatch):
    """Sahte Gemini: hangi modelin ne yapacağını behavior sözlüğü belirler, çağrılar calls listesine yazılır."""
    monkeypatch.setenv("GEMINI_MODELS", "guclu,orta,hafif-lite")
    get_settings.cache_clear()
    llm._blocked.clear()

    class Models:
        calls: list[str] = []
        behavior: dict = {}

        def generate_content(self, *, model, contents, config):
            assert config.response_schema is Out and config.response_mime_type == "application/json"
            self.calls.append(model)
            result = self.behavior.get(model, Resp())
            if isinstance(result, Exception):
                raise result
            return result

    m = Models()
    m.calls, m.behavior = [], {}
    monkeypatch.setattr(llm, "gemini_client", lambda: type("C", (), {"models": m})())
    yield m
    llm._blocked.clear()
    get_settings.cache_clear()


def test_missing_gemini_key_gives_turkish_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    llm.gemini_client.cache_clear()
    with pytest.raises(llm.LLMError, match="GEMINI_API_KEY"):
        llm.parse("x", Out, system="s")
    get_settings.cache_clear()


def test_strong_model_first_and_lite_first_for_light_work(models):
    assert llm.parse("x", Out, system="s", effort="high") == Out(title="Türev")
    llm.parse("x", Out, system="s", effort="low")
    assert models.calls == ["guclu", "hafif-lite"]


def test_quota_moves_to_next_model_and_skips_blocked_one(models):
    models.behavior["guclu"] = _quota("GenerateRequestsPerDayPerProjectPerModel-FreeTier")
    llm.parse("x", Out, system="s")
    llm.parse("x", Out, system="s")
    assert models.calls == ["guclu", "orta", "orta"]


def test_all_models_exhausted(models):
    models.behavior = {m: _quota() for m in ("guclu", "orta", "hafif-lite")}
    for _ in range(2):  # ikinci denemede hepsi bekletildiği için hiç istek atılmaz
        with pytest.raises(llm.LLMError, match="sınırı doldu"):
            llm.parse("x", Out, system="s")
    assert len(models.calls) == 3


def test_bad_key_is_not_retried(models):
    models.behavior["guclu"] = errors.ClientError(400, {"error": {"code": 400, "message": "API key not valid", "status": "INVALID"}})
    with pytest.raises(llm.LLMError, match="anahtarı geçersiz"):
        llm.parse("x", Out, system="s")
    assert models.calls == ["guclu"]
