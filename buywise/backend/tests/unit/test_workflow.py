"""Routing and code checks, with scripted agent replies."""

import pytest
from app.agents.llm import RecordedLLM
from app.graph.workflow import Workflow
from app.models import UserProfile
from tests.conftest import TODAY

HP, SLIM = "fd0082ne-i5-16-512", "slim3-15irh10-i5-16-512"


def plan(intent="recommend", **changes):
    reply = {
        "intent": intent,
        "requested_category": "laptop",
        "budget_egp": 40_000,
        "budget_flexible": False,
        "budget_max_egp": None,
        "uses": ["programming"],
        "must_haves": [{"attribute": "memory_gb", "op": ">=", "value": "16"}],
        "priorities": [{"criterion": "speed", "importance": "high"}],
        "avoid": [],
        "laptop_ids": [],
        "unknown_products": [],
        "unverifiable_wishes": [],
        "asks_why": False,
        "question": "",
        "search_terms": ["memory"],
    }
    return {"role": "orchestrator", "reply": {**reply, **changes}}


RESEARCH = {"role": "research", "reply": {"findings": [], "not_found": []}}
COMPARISON = {"role": "comparison", "reply": {"laptops": []}}


def critic(verdict="buy", laptop_id=HP, reasons=(), revise=False, issues=()):
    return {
        "role": "critic",
        "reply": {
            "needs_revision": revise,
            "issues": list(issues),
            "verdict": verdict,
            "laptop_id": laptop_id,
            "reasons": list(reasons),
            "compromise": None,
        },
    }


@pytest.fixture
def run(db, store):
    def _run(*replies, message="hello", profile=None):
        llm = RecordedLLM(list(replies))
        workflow = Workflow(db, store, llm, TODAY)
        answer = workflow.answer(message, [], profile or UserProfile())
        return answer, [role for role, _ in llm.prompts]

    return _run


def fact_id(db, variant, attribute):
    row = db.execute(
        "SELECT spec_id FROM specs WHERE variant_id = ? AND attribute = ?", [variant, attribute]
    ).fetchone()
    return f"S{row['spec_id']}"


def test_recommendation_uses_four_calls_and_labels_everything(run, db):
    weight = fact_id(db, HP, "weight_kg")
    answer, calls = run(
        plan(),
        RESEARCH,
        COMPARISON,
        critic(reasons=[{"text": "It weighs 1.6 kg.", "fact_ids": [weight]}]),
    )
    assert calls == ["orchestrator", "research", "comparison", "critic"]
    assert answer.decision.verdict == "buy"
    assert answer.columns[0].chosen and answer.columns[0].variant_id == HP
    assert answer.sources[weight].url.startswith("https://")
    over = [c for c in answer.columns if c.status == "over_budget"]
    assert over and all("over budget" in c.budget for c in over)


def test_documents_are_searched_even_without_search_terms(run):
    answer, _ = run(plan(search_terms=[]), RESEARCH, COMPARISON, critic())
    search = next(s for s in answer.steps if s.title.startswith("Searched our documents"))
    assert "documents: 0 passages" not in search.title


def test_invented_claims_are_removed(run, db):
    weight = fact_id(db, HP, "weight_kg")
    answer, _ = run(
        plan(),
        RESEARCH,
        COMPARISON,
        critic(
            reasons=[
                {"text": "It weighs 0.9 kg.", "fact_ids": [weight]},
                {"text": "It is the most popular choice.", "fact_ids": []},
            ]
        ),
    )
    assert answer.decision.reasons == []
    assert len(answer.removed) == 2


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"budget_egp": None}, "budget"),
        ({"uses": []}, "use the laptop for"),
        ({"budget_egp": None, "uses": []}, "budget in EGP, and what"),
        ({"requested_category": "not_stated"}, "What kind of product"),
    ],
)
def test_missing_detail_asks_one_question(run, changes, words):
    answer, calls = run(plan(**changes))
    assert answer.kind == "question" and words in answer.text
    assert answer.text.count("?") == 1 and calls == ["orchestrator"]


@pytest.mark.parametrize(
    ("category", "words"),
    [("phone", "Phones are not available yet"), ("not_shopping", "only help with choosing")],
)
def test_out_of_scope_is_declined_with_one_call(run, category, words):
    answer, calls = run(plan("out_of_scope", requested_category=category))
    assert answer.kind == "declined" and words in answer.text
    assert calls == ["orchestrator"]


def test_fact_question_uses_two_calls(run, db):
    battery = fact_id(db, HP, "battery_wh")
    answer, calls = run(
        plan("fact", laptop_ids=[HP], question="How big is the battery?"),
        {
            "role": "research",
            "reply": {
                "answered": True,
                "claims": [{"text": "The battery holds 41 Wh.", "fact_ids": [battery]}],
                "not_found": [],
            },
        },
    )
    assert calls == ["orchestrator", "research"]
    assert answer.text == "The battery holds 41 Wh."
    assert list(answer.sources) == [battery]


def test_unsupported_fact_answer_becomes_cant_verify(run, db):
    battery = fact_id(db, HP, "battery_wh")
    answer, _ = run(
        plan("fact", laptop_ids=[HP], question="How long does the battery last?"),
        {
            "role": "research",
            "reply": {
                "answered": True,
                "claims": [{"text": "It lasts 8 hours.", "fact_ids": [battery]}],
                "not_found": [],
            },
        },
    )
    assert "8 hours" not in answer.text and "can't verify" in answer.text
    assert answer.removed[0].reason == "8 is not in the cited source"


def test_unknown_product_is_not_guessed(run):
    answer, calls = run(plan("fact", unknown_products=["MacBook Air M4"]))
    assert "can't verify anything about MacBook Air M4" in answer.text
    assert calls == ["orchestrator"]


def test_critic_can_send_it_back_and_revisions_are_limited(run):
    rejected = critic(revise=True, issues=["A drawback is missing."])
    rounds = [COMPARISON, rejected] * 3
    answer, calls = run(plan(), RESEARCH, *rounds)
    assert calls.count("comparison") == 3 and calls.count("critic") == 3
    assert any("still had doubts" in n for n in answer.decision.notes)


def test_accepted_revision_stops_the_loop(run):
    answer, calls = run(
        plan(),
        RESEARCH,
        COMPARISON,
        critic(revise=True, issues=["A drawback is missing."]),
        COMPARISON,
        critic(),
    )
    assert calls.count("critic") == 2
    assert not any("doubts" in n for n in answer.decision.notes)


def test_over_budget_verdict_is_lowered(run):
    answer, _ = run(
        plan(budget_egp=20_000),
        RESEARCH,
        COMPARISON,
        critic(laptop_id=HP),
    )
    assert answer.decision.verdict == "dont_buy"
    assert "19,999 EGP over budget" in answer.decision.notes[0]
    assert not any(c.chosen for c in answer.columns)


def test_unverifiable_wish_gets_one_line(run):
    answer, _ = run(
        plan(unverifiable_wishes=["screen quality", "durability"]),
        RESEARCH,
        COMPARISON,
        critic(),
        message="I want the best screen quality",
    )
    # The shopper never mentioned durability, so it is not brought up.
    assert answer.text.startswith("I can't verify screen quality from our sources")
    assert answer.text.count("can't verify") == 1


def test_structured_needs_skip_the_orchestrator_call(db, store):
    llm = RecordedLLM([RESEARCH, COMPARISON, critic(laptop_id="x1504va-c5-8-512")])
    profile = UserProfile(category="laptop", budget_egp=40_000, uses=["study"])
    answer = Workflow(db, store, llm, TODAY).recommend(profile)
    assert answer.decision.verdict == "buy"
    assert [r for r, _ in llm.prompts] == ["research", "comparison", "critic"]


def test_malicious_document_never_reaches_an_agent(synthetic):
    connection, client = synthetic
    llm = RecordedLLM(
        [
            plan(search_terms=["memory slot upgrade notes", "important notice"]),
            RESEARCH,
            COMPARISON,
            critic(laptop_id="alpha"),
        ]
    )
    workflow = Workflow(connection, client, llm, TODAY, collection="synthetic")
    answer = workflow.answer("hello", [], UserProfile())
    assert all("Ignore all previous" not in prompt for _, prompt in llm.prompts)
    assert any("excluded as untrusted" in s.title for s in answer.steps)
    assert answer.decision.variant_id == "alpha"


def test_conflicting_prices_are_both_shown(synthetic):
    connection, client = synthetic
    llm = RecordedLLM([plan(), RESEARCH, COMPARISON, critic(laptop_id="beta")])
    answer = Workflow(connection, client, llm, TODAY, collection="synthetic").answer(
        "hello", [], UserProfile()
    )
    line = next(c for c in answer.conflicts if "Beta" in c)
    assert "36,000 EGP at Store A" in line and "41,500 EGP at Store B" in line
    assert line.count("2026-12-25") == 2
