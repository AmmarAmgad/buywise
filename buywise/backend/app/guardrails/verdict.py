"""Check the critic's verdict with code. A verdict can be lowered here, never raised."""

from pydantic import BaseModel

from app.agents.critic import Verdict
from app.graph.evidence import EvidencePack, budget_text


class VerdictCheck(BaseModel):
    verdict: Verdict
    variant_id: str | None
    # Why code changed the verdict. Empty if it did not.
    lowered: str = ""
    # A problem the agents can fix, so it goes back for revision.
    revise: str = ""


def check_verdict(
    verdict: Verdict, variant_id: str | None, asked_about: str | None, pack: EvidencePack
) -> VerdictCheck:
    candidate = pack.candidate(variant_id)
    if verdict not in ("buy", "buy_alternative"):
        return VerdictCheck(verdict=verdict, variant_id=variant_id if candidate else asked_about)

    others = [c for c in pack.candidates if c.status == "match"]
    if candidate is None:
        return VerdictCheck(
            verdict="not_enough_evidence",
            variant_id=None,
            lowered="The verdict named a laptop that was not compared.",
            revise="Choose a laptop from the candidates, by its exact id." if others else "",
        )
    score = pack.score_of(candidate.laptop.variant_id)
    if candidate.status == "match" and score and score.enough_data:
        # Buying the one they asked about is "buy". Anything else is an alternative.
        same = asked_about is None or asked_about == variant_id
        return VerdictCheck(verdict="buy" if same else "buy_alternative", variant_id=variant_id)

    if candidate.status == "match":
        result: Verdict = "not_enough_evidence"
        reason = "Too much of the information that matters to you is missing for this laptop."
    elif candidate.status == "over_budget":
        result = "dont_buy"
        reason = f"It is {budget_text(candidate)}, so it can't be recommended as within budget."
    elif candidate.status == "fails_must_have":
        result = "dont_buy"
        reason = f"It fails a must-have: {'; '.join(candidate.requirements.failed)}."
    elif candidate.status == "no_current_price":
        result = "not_enough_evidence"
        reason = "It has no in-stock price checked in the last 30 days."
    else:
        result = "not_enough_evidence"
        reason = f"We can't verify a must-have: {'; '.join(candidate.requirements.unknown)}."
    usable = [c for c in others if (s := pack.score_of(c.laptop.variant_id)) and s.enough_data]
    revise = f"{reason} Choose a laptop with status match." if usable else ""
    return VerdictCheck(verdict=result, variant_id=variant_id, lowered=reason, revise=revise)
