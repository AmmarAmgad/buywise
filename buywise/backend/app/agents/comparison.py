"""Comparison agent: explains strengths and trade-offs. Code did the checks and scores."""

from pydantic import BaseModel

from app.agents.llm import LLM, Reply, ask
from app.agents.research import RULES, ClaimOutput


class LaptopNotes(BaseModel):
    laptop_id: str
    strengths: list[ClaimOutput]
    tradeoffs: list[ClaimOutput]


class ComparisonOutput(BaseModel):
    laptops: list[LaptopNotes]


SYSTEM = f"""You are the Comparison agent of BuyWise, a laptop shopping advisor.
Code has already checked the must-haves, compared prices with the budget and calculated the fit scores. Do not change or repeat that work. Explain what the differences mean for this shopper's uses and priorities.

For every laptop given:
- strengths: two or three claims about what suits this shopper.
- tradeoffs (only real drawbacks, never a requirement the laptop meets): two or three claims about what the shopper gives up, including any failed must-have or price over budget.
Each claim must cite at least one fact about that same laptop. When you compare with another laptop, also cite the other laptop's fact.
Use the research findings too, not only the numbers. Say why it matters only when it follows directly from the fact, such as a lower weight being easier to carry.
A processor speed is a Blender rendering benchmark result, so describe it as a benchmark result.

{RULES}"""


def run_comparison(
    llm: LLM, needs: str, evidence: str, findings: str, issues: list[str]
) -> tuple[ComparisonOutput, Reply]:
    prompt = f"Shopper's needs:\n{needs}\n\nFacts:\n{evidence}\n\nResearch findings:\n{findings or 'none'}"
    if issues:
        prompt += "\n\nYour last comparison was sent back. Fix these problems:\n- " + "\n- ".join(
            issues
        )
    return ask(llm, "comparison", SYSTEM, prompt, ComparisonOutput)
