"""Replay the latest live run of every test question. Uses no quota."""

import pytest

from tests.scenarios.run import recordings, replay
from tests.scenarios.scenarios import SCENARIOS


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: f"{s.number}-{s.title}")
def test_latest_recorded_run_passes(scenario):
    runs = recordings(scenario.number)
    assert runs, "Run this scenario live first"
    answer, problems, saved = replay(scenario, runs[-1])
    assert saved["question"] == scenario.question
    assert problems == []
    # The published result must be what the current code still gives.
    assert answer.text == saved["answer"]
