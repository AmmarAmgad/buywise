import json

import pytest
from app.agents.llm import LLMError, RecordedLLM
from app.api.main import create_app
from fastapi.testclient import TestClient
from tests.conftest import TODAY
from tests.unit.test_workflow import COMPARISON, RESEARCH, critic, plan


class SwitchableLLM:
    """Lets each test choose the replies."""

    def __init__(self):
        self.inner = RecordedLLM([])

    def generate(self, *args):
        if isinstance(self.inner, Exception):
            raise self.inner
        return self.inner.generate(*args)


@pytest.fixture(scope="module")
def llm():
    return SwitchableLLM()


@pytest.fixture(scope="module")
def client(llm):
    with TestClient(create_app(llm, TODAY)) as test_client:
        yield test_client


def start(client):
    return client.post("/api/sessions").json()["session_id"]


def send(client, session_id, text="hello"):
    response = client.post(f"/api/sessions/{session_id}/messages", json={"text": text})
    return [json.loads(line) for line in response.text.splitlines()]


def test_session_says_what_it_covers(client):
    info = client.post("/api/sessions").json()
    assert info["laptops"] == 12 and info["prices_checked"] == "2026-12-25"


def test_steps_are_streamed_before_the_answer(client, llm):
    llm.inner = RecordedLLM([plan(), RESEARCH, COMPARISON, critic()])
    events = send(client, start(client))
    assert [e["type"] for e in events][-1] == "answer"
    agents = [e["step"]["agent"] for e in events[:-1]]
    for agent in ("Orchestrator", "Research", "Comparison", "Decision & Critic", "Claim check"):
        assert agent in agents
    assert events[-1]["answer"]["decision"]["verdict"] == "buy"


def test_needs_are_remembered_within_a_session_only(client, llm):
    first = start(client)
    llm.inner = RecordedLLM([plan(uses=[])])
    send(client, first)
    recorded = RecordedLLM([plan(uses=[]), plan(uses=[])])
    llm.inner = recorded
    send(client, first)
    send(client, start(client))
    assert '"budget_egp": 40000' in recorded.prompts[0][1]
    assert '"budget_egp": null' in recorded.prompts[1][1]


def test_why_question_gets_the_facts_of_both_laptops(client, llm):
    session = start(client)
    llm.inner = RecordedLLM([plan(), RESEARCH, COMPARISON, critic()])
    send(client, session)
    other = "fd1052ne-u7-16-512"
    why = plan("fact", laptop_ids=[other], asks_why=True, question="Why not the HP 15-fd1052ne?")
    reply = {"answered": False, "claims": [], "not_found": []}
    recorded = RecordedLLM([why, {"role": "research", "reply": reply}])
    llm.inner = recorded
    send(client, session)
    prompt = recorded.prompts[1][1]
    assert "We recommended the HP 15-fd0082ne" in prompt
    assert "fd0082ne-i5-16-512" in prompt and other in prompt


@pytest.mark.parametrize("text", ["", "   ", "x" * 1001])
def test_bad_messages_are_rejected(client, text):
    response = client.post(f"/api/sessions/{start(client)}/messages", json={"text": text})
    assert response.status_code == 422


def test_unknown_session_and_product(client):
    assert client.post("/api/sessions/none/messages", json={"text": "hi"}).status_code == 404
    assert client.get("/api/products/none").status_code == 404


def test_product_has_specs_offers_and_sources(client):
    product = client.get("/api/products/fd1052ne-u7-16-512").json()
    assert len(product["offers"]) == 2
    assert all(f["url"].startswith("https://") for f in product["facts"])


def test_gemini_failure_is_explained_and_the_session_survives(client, llm):
    session = start(client)
    llm.inner = LLMError("The free Gemini limit has been reached.")
    answer = send(client, session)[-1]["answer"]
    assert answer["kind"] == "error" and "limit" in answer["text"]
    llm.inner = RecordedLLM([plan(uses=[])])
    assert send(client, session)[-1]["answer"]["kind"] == "question"


def test_unexpected_failure_hides_details(client, llm):
    session = start(client)
    llm.inner = RuntimeError("secret detail")
    answer = send(client, session)[-1]["answer"]
    assert answer["kind"] == "error" and "secret" not in answer["text"]


OPTIONS = {
    "category": "laptop",
    "budget_egp": 40_000,
    "uses": ["Programming"],
    "must_haves": [{"attribute": "memory_gb", "op": ">=", "value": "16"}],
    "priorities": {"speed": "high"},
}


def test_options_are_shared_with_the_chat(client, llm):
    session = start(client)
    saved = client.put(f"/api/sessions/{session}/profile", json=OPTIONS)
    assert saved.json()["budget_egp"] == 40_000
    llm.inner = RecordedLLM([RESEARCH, COMPARISON, critic()])
    response = client.post(f"/api/sessions/{session}/recommendation")
    answer = json.loads(response.text.splitlines()[-1])["answer"]
    assert answer["decision"]["verdict"] == "buy"

    why = plan("fact", laptop_ids=["fd1052ne-u7-16-512"], asks_why=True)
    reply = {"answered": False, "claims": [], "not_found": []}
    recorded = RecordedLLM([why, {"role": "research", "reply": reply}])
    llm.inner = recorded
    send(client, session, "Why not the other HP?")
    assert '"budget_egp": 40000' in recorded.prompts[0][1]
    assert "We recommended the HP 15-fd0082ne" in recorded.prompts[1][1]


@pytest.mark.parametrize(
    "change",
    [
        {"budget_egp": 0},
        {"category": "phone"},
        {"uses": ["x" * 101]},
        {"must_haves": [{"attribute": "memory_gb", "op": ">=", "value": "lots"}]},
        {"priorities": {"beauty": "high"}},
    ],
)
def test_bad_options_are_rejected(client, change):
    url = f"/api/sessions/{start(client)}/profile"
    assert client.put(url, json={**OPTIONS, **change}).status_code == 422


def test_incomplete_options_ask_for_the_rest(client, llm):
    session = start(client)
    client.put(f"/api/sessions/{session}/profile", json={**OPTIONS, "budget_egp": None})
    llm.inner = RecordedLLM([])
    response = client.post(f"/api/sessions/{session}/recommendation")
    answer = json.loads(response.text.splitlines()[-1])["answer"]
    assert answer["kind"] == "question" and "budget" in answer["text"]


def test_second_message_waits_for_the_first(client):
    session_id = start(client)
    session = client.app.state.sessions.get(session_id)
    session.busy.acquire()
    response = client.post(f"/api/sessions/{session_id}/messages", json={"text": "hi"})
    session.busy.release()
    assert response.status_code == 409
