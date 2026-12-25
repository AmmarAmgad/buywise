"""Run the test questions, from the buywise folder with PYTHONPATH set to backend.

python -m tests.scenarios.run 6            show the latest recorded run of test 6, no quota used
python -m tests.scenarios.run 6 --live     ask Gemini again and record the run
python -m tests.scenarios.run --report     write docs/test-results.md from the recordings
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from app.agents.llm import GeminiLLM, RecordedLLM, RecordingLLM
from app.cli import show, show_step
from app.config import CHROMA_DIR, DB_PATH, ROOT
from app.data.build import connect, ensure_built, fill
from app.data.catalog import read_catalog
from app.graph.result import Answer
from app.graph.workflow import Workflow
from app.models import UserProfile
from app.tools.documents import COLLECTION, index_documents, open_store

from tests.scenarios.scenarios import SCENARIOS, Scenario

RECORDINGS = Path(__file__).parent / "recordings"
SYNTHETIC = Path(__file__).parents[1] / "synthetic" / "data"
REPORT = ROOT / "docs" / "test-results.md"


class PromptLog:
    """Keeps the prompts, so a check can look at what the agents saw."""

    def __init__(self, inner) -> None:
        self.inner = inner
        self.prompts: list[str] = []

    def generate(self, role, system, prompt, schema):
        self.prompts.append(prompt)
        return self.inner.generate(role, system, prompt, schema)


def open_data(synthetic: bool):
    if not synthetic:
        ensure_built()
        return connect(DB_PATH), open_store(CHROMA_DIR), COLLECTION
    connection, store = connect(":memory:"), open_store(None)
    fill(connection, read_catalog(SYNTHETIC))
    index_documents(connection, store, "synthetic")
    return connection, store, "synthetic"


def run(scenario: Scenario, llm, today: date, on_step=None) -> tuple[Answer, list[str]]:
    """Returns the answer and the problems found."""
    connection, store, collection = open_data(scenario.synthetic)
    log = PromptLog(llm)
    workflow = Workflow(connection, store, log, today, on_step, collection)
    answer = workflow.answer(scenario.question, [], UserProfile())
    connection.close()
    return answer, scenario.check(answer, log.prompts)


def recordings(number: int) -> list[Path]:
    return sorted(RECORDINGS.glob(f"{number:02}-run*.json"))


def replay(scenario: Scenario, path: Path, on_step=None) -> tuple[Answer, list[str], dict]:
    saved = json.loads(path.read_text(encoding="utf-8"))
    today = date.fromisoformat(saved["date"])
    return *run(scenario, RecordedLLM(saved["replies"]), today, on_step), saved


def record(scenario: Scenario, on_step=None) -> tuple[Answer, list[str]]:
    llm = RecordingLLM(GeminiLLM())
    today = date.today()
    answer, found = run(scenario, llm, today, on_step)
    path = RECORDINGS / f"{scenario.number:02}-run{len(recordings(scenario.number)) + 1}.json"
    saved = {
        "date": today.isoformat(),
        "question": scenario.question,
        "passed": not found,
        "problems": found,
        "answer": answer.text,
        "verdict": answer.decision.headline if answer.decision else "",
        "removed_claims": [r.model_dump() for r in answer.removed],
        "replies": llm.replies,
    }
    path.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return answer, found


def write_report() -> None:
    lines = [
        "# Test results",
        "",
        "Nine test questions, each asked live to Gemini. The replies are saved in "
        "`backend/tests/scenarios/recordings` and replayed in CI. The pass conditions are code, in "
        "`backend/tests/scenarios/scenarios.py`.",
        "",
        "| # | Scenario | Pass condition | Live runs | Latest result |",
        "|---|---|---|---|---|",
    ]
    details = []
    for s in SCENARIOS:
        runs = [json.loads(p.read_text(encoding="utf-8")) for p in recordings(s.number)]
        if not runs:
            lines.append(f"| {s.number} | {s.title} | {s.condition} | 0 | Not run |")
            continue
        result = "Passed" if runs[-1]["passed"] else "Failed"
        lines.append(f"| {s.number} | {s.title} | {s.condition} | {len(runs)} | {result} |")
        details += [f"## {s.number}. {s.title}", "", f"**Question:** {s.question}", ""]
        if s.synthetic:
            details += ["Uses the invented test catalog, not real laptops.", ""]
        for i, r in enumerate(runs, 1):
            models = ", ".join(dict.fromkeys(x["model"] for x in r["replies"]))
            details += [
                f"**Run {i}, {r['date']}: {'passed' if r['passed'] else 'failed'}** "
                f"({len(r['replies'])} calls, {models})",
                "",
            ]
            details += [f"- Problem: {p}" for p in r["problems"]]
            details += [f"- Note: {r['note']}"] if r.get("note") else []
            details += [f"- Verdict: {r['verdict']}"] if r["verdict"] else []
            details += [f"- Answer: {r['answer']}"]
            details += [
                f"- Claim removed by code: “{c['text']}” Reason: {c['reason']}."
                for c in r["removed_claims"]
            ]
            details.append("")
    limits = [
        "",
        "## Limits of these tests",
        "",
        "- Each question was run once, and again only after a fix, to save the free quota. "
        "One run can't show how consistent the answers are.",
        "- Answers do vary. The three runs of test 2 gave no priorities, so the Orchestrator "
        "inferred them, and run 2 picked a different laptop from runs 1 and 3. Stating "
        "priorities leaves less to infer.",
        "- The critic is set to use `gemini-3.8-flash`, but it was overloaded in every run that reached it. "
        "These answers come from the fallback, `gemini-3.5-flash-lite`.",
        "- CI replays saved replies. It checks our code, not whether Gemini would answer "
        "the same way today.",
        "",
    ]
    REPORT.write_text("\n".join(lines + limits + details).rstrip() + "\n", encoding="utf-8")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run the BuyWise test questions")
    parser.add_argument("numbers", nargs="*", type=int, help="default: all")
    parser.add_argument("--live", action="store_true", help="ask Gemini and record the run")
    parser.add_argument("--report", action="store_true", help="write docs/test-results.md")
    options = parser.parse_args()
    if options.report:
        write_report()
        return
    failed = 0
    for scenario in SCENARIOS:
        if options.numbers and scenario.number not in options.numbers:
            continue
        print(f"\n{'#' * 70}\nTest {scenario.number}: {scenario.title}\n{scenario.question}")
        if options.live:
            answer, found = record(scenario, show_step)
        else:
            answer, found, _ = replay(scenario, recordings(scenario.number)[-1], show_step)
        show(answer)
        print(f"\nTest {scenario.number}: {'FAILED: ' + '; '.join(found) if found else 'PASSED'}")
        failed += bool(found)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
