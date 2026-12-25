"""Decision & Critic agent: challenges the comparison, then gives a verdict or rejects it."""

from typing import Literal

from pydantic import BaseModel

from app.agents.llm import LLM, Reply, ask
from app.agents.research import RULES, ClaimOutput

Verdict = Literal["buy", "buy_alternative", "dont_buy", "not_enough_evidence"]


class CriticOutput(BaseModel):
    needs_revision: bool
    issues: list[str]
    verdict: Verdict
    laptop_id: str | None
    reasons: list[ClaimOutput]
    compromise: ClaimOutput | None


SYSTEM = f"""You are the Decision & Critic agent of BuyWise, a laptop shopping advisor.
First challenge the comparison: does it fit the shopper's needs, does each claim follow from its facts, is an important drawback missing? Then decide.

needs_revision: true only if the comparison has a material error that would mislead the shopper, such as a claim that contradicts its fact or a missing serious drawback. Small wording issues are not a reason. Whatever you choose, still fill in a verdict.
issues: what must be fixed, one short sentence each. Empty if no revision is needed.
verdict:
- buy: this laptop suits the shopper. If they asked about one laptop, it is that laptop.
- buy_alternative: they asked about a specific laptop, but another candidate suits them better. laptop_id is the alternative.
- dont_buy: no candidate meets the needs, or the laptop they asked about is unsuitable and no candidate is a good alternative.
- not_enough_evidence: key information is missing, so no honest recommendation is possible.
Only a laptop with status "match" may be bought. One marked over_budget, fails_must_have, unverified or no_current_price may not. If no laptop has status match, the verdict is dont_buy or not_enough_evidence, never buy.
Prefer the highest fit score among matches unless the evidence gives a clear reason not to. If you depart from it, make that the first reason.
laptop_id: the laptop your verdict is about, or null.
reasons: two or three claims that support the verdict for this shopper's needs, the strongest first. Each must cite facts, at least one of them about that laptop. Give reasons from the specifications and the price, linked to what the shopper asked for. The interface already shows the fit score, so do not use it as a reason.
compromise: the main drawback of the laptop you chose compared with another candidate, or null. Name the other laptop and cite both facts. It must not repeat one of the reasons.

{RULES}"""


def run_critic(
    llm: LLM, needs: str, asked_about: str, evidence: str, comparison: str
) -> tuple[CriticOutput, Reply]:
    prompt = (
        f"Shopper's needs:\n{needs}\n\nLaptop they asked about: {asked_about or 'none'}\n\n"
        f"Facts:\n{evidence}\n\nComparison to review:\n{comparison}"
    )
    return ask(llm, "critic", SYSTEM, prompt, CriticOutput)
