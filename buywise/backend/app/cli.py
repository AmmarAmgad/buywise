"""Use BuyWise from the command line: python -m app.cli "your question" """

import sys

from app.agents.llm import GeminiLLM, ResponseCache
from app.config import CHROMA_DIR, DB_PATH, LLM_CACHE_PATH
from app.data.build import connect, ensure_built
from app.graph.result import Answer, Step
from app.graph.workflow import Workflow
from app.models import UserProfile
from app.tools.documents import open_store


def show_step(step: Step) -> None:
    source = f" [{step.model}{', from cache' if step.cached else ''}]" if step.model else ""
    print(f"\n{step.agent}: {step.title}{source}")
    for line in step.details:
        print(f"    {line}")


def show(answer: Answer) -> None:
    print(f"\n{'=' * 70}\n{answer.text}\n")
    if answer.decision:
        print(answer.decision.headline.upper())
        for claim in answer.decision.reasons:
            print(f"  + {claim.text} {claim.fact_ids}")
        if answer.decision.compromise:
            print(f"  The compromise: {answer.decision.compromise.text}")
        for note in answer.decision.notes:
            print(f"  Note: {note}")
    for c in answer.columns:
        score = "disqualified" if c.disqualified else c.score
        print(f"\n  {c.name}: {c.price.text} ({c.price_note}), {c.budget}, score {score}")
        for claim in c.strengths:
            print(f"    + {claim.text}")
        for claim in c.tradeoffs:
            print(f"    - {claim.text}")
    for line in answer.conflicts + answer.gaps:
        print(f"  ! {line}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ensure_built()
    llm = GeminiLLM(ResponseCache(LLM_CACHE_PATH))
    workflow = Workflow(connect(DB_PATH), open_store(CHROMA_DIR), llm, on_step=show_step)
    profile, history = UserProfile(), []
    message = " ".join(sys.argv[1:])
    while message := message or input("\nYou: ").strip():
        answer = workflow.answer(message, history, profile)
        show(answer)
        profile = answer.profile
        history += [("shopper", message), ("buywise", answer.text)]
        if len(sys.argv) > 1:
            break
        message = ""


if __name__ == "__main__":
    main()
