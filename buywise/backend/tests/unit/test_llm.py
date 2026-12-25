from types import SimpleNamespace

import pytest
from app import config
from app.agents import llm as module
from app.agents.llm import GeminiLLM, LLMError, ResponseCache, ask, retry_delay
from google.genai import errors
from pydantic import BaseModel


class Reply(BaseModel):
    ok: bool


GOOD = '{"ok": true}'


def api_error(code, message="problem"):
    return errors.APIError(code, {"error": {"code": code, "message": message}})


class FakeClient:
    """Returns or raises the given outcomes in order and records the models used."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.used = []
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, model, contents, config):
        self.used.append(model)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    seen = []
    monkeypatch.setattr(module.time, "sleep", seen.append)
    return seen


def test_repeated_request_uses_no_quota():
    client = FakeClient(GOOD)
    llm = GeminiLLM(ResponseCache(":memory:"), client)
    first = llm.generate("research", "s", "p", Reply)
    second = llm.generate("research", "s", "p", Reply)
    assert (first.cached, second.cached) == (False, True)
    assert len(client.used) == 1


def test_changed_data_is_a_new_request():
    client = FakeClient(GOOD, GOOD)
    llm = GeminiLLM(ResponseCache(":memory:"), client)
    llm.generate("research", "s", "price 1", Reply)
    llm.generate("research", "s", "price 2", Reply)
    assert len(client.used) == 2


def test_rate_limit_is_retried_once_after_the_delay(waits):
    client = FakeClient(api_error(429, "Please retry in 7s."), GOOD)
    assert GeminiLLM(client=client).generate("research", "s", "p", Reply).text == GOOD
    assert waits == [8.0]


def test_rate_limit_twice_is_reported_clearly():
    client = FakeClient(api_error(429), api_error(429))
    with pytest.raises(LLMError, match="free Gemini limit"):
        GeminiLLM(client=client).generate("research", "s", "p", Reply)
    assert len(client.used) == 2


def test_long_wait_is_not_attempted(waits):
    client = FakeClient(api_error(429, "Please retry in 900s."))
    with pytest.raises(LLMError, match="free Gemini limit"):
        GeminiLLM(client=client).generate("research", "s", "p", Reply)
    assert waits == []


def test_critic_falls_back_and_records_the_model():
    client = FakeClient(api_error(429), GOOD)
    reply = GeminiLLM(client=client).generate("critic", "s", "p", Reply)
    assert client.used == [config.CRITIC_MODEL, config.MAIN_MODEL]
    assert reply.model == config.MAIN_MODEL


def test_busy_critic_model_is_skipped_for_a_while():
    client = FakeClient(api_error(503), GOOD, GOOD)
    llm = GeminiLLM(client=client)
    llm.generate("critic", "s", "p", Reply)
    llm.generate("critic", "s", "q", Reply)
    assert client.used == [config.CRITIC_MODEL, config.MAIN_MODEL, config.MAIN_MODEL]


def test_bad_key_is_not_retried():
    client = FakeClient(api_error(400))
    with pytest.raises(LLMError, match="error 400"):
        GeminiLLM(client=client).generate("critic", "s", "p", Reply)
    assert len(client.used) == 1


def test_malformed_reply_is_requested_once_more_and_never_cached():
    client = FakeClient("not json", GOOD)
    result, _ = ask(GeminiLLM(ResponseCache(":memory:"), client), "research", "s", "p", Reply)
    assert result.ok
    with pytest.raises(LLMError, match="usable answer"):
        ask(GeminiLLM(client=FakeClient("no", "no")), "research", "s", "p", Reply)


def test_missing_key_is_explained(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / "none")
    with pytest.raises(LLMError, match="key is missing"):
        GeminiLLM().generate("research", "s", "p", Reply)


def test_retry_delay_reads_both_formats():
    assert retry_delay(Exception("'retryDelay': '17s'")) == 18
    assert retry_delay(Exception("nothing")) == 5
