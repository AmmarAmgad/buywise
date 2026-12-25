"""Research agent: picks the relevant evidence from the facts and passages code found."""

import re

from pydantic import BaseModel

from app.agents.llm import LLM, Reply, ask
from app.graph.evidence import EvidencePack, describe_laptops
from app.guardrails.untrusted import DATA_RULE, as_data
from app.models import Claim, Laptop


class ClaimOutput(BaseModel):
    text: str
    fact_ids: list[str]


class FindingOutput(BaseModel):
    laptop_id: str
    text: str
    fact_ids: list[str]


class ResearchOutput(BaseModel):
    findings: list[FindingOutput]
    not_found: list[str]


class FactAnswerOutput(BaseModel):
    answered: bool
    claims: list[ClaimOutput]
    not_found: list[str]


RULES = f"""Rules for every claim:
- State only what the cited facts or passages say. Never use your own knowledge and never estimate.
- fact_ids lists the ids in square brackets, or the passage ids, that contain the information. Copy ids exactly.
- Copy numbers and units exactly. Never calculate.
- One short plain sentence. No opinions and no marketing words. Put ids only in fact_ids, never in the text.
- If a passage does not mention something, that does not prove the laptop lacks it. "On board" memory does not by itself mean it can't be extended.
{DATA_RULE}"""

FINDINGS_SYSTEM = f"""You are the Research agent of BuyWise, a laptop shopping advisor.
You get numbered facts about candidate laptops and passages from their documents. Pick the evidence that matters for this shopper. Another agent does the comparison, so do not recommend anything.

findings: for each laptop, up to three findings that matter for the shopper's uses and that the numbered facts do not already state, for example whether memory can be upgraded, how many drives fit, or which ports it has. laptop_id is the id in brackets after the name. A specification sheet can list several options for one model. If the passage does not say which option this version has, leave it out.
not_found: things this shopper cares about that neither the facts nor the passages cover. A few words each, at most three.

{RULES}"""

ANSWER_SYSTEM = f"""You are the Research agent of BuyWise, a laptop shopping advisor.
Answer the shopper's question using only the numbered facts and the passages.

answered: true only if the evidence answers the question itself. Related information is not an answer.
claims: if answered, one to four claims that answer it. If not answered, leave it empty, or give at most one claim with the closest related fact.
not_found: if something in the question is not covered by the evidence, name it in a few words, such as "battery life in hours".
If they ask why a laptop was not recommended, name the must-have it fails or say that it is over budget. If it is neither, give the one or two facts where the recommended laptop does better for their priorities, with the numbers of both laptops, and cite both. Also confirm any advantage the shopper mentions, such as a lower price.
A specification sheet can list several options for one model. If the evidence does not say which option this version has, say so in the claim and do not pick one.

{RULES}"""


def _evidence_text(pack: EvidencePack, laptops: list[Laptop], names: dict[str, str]) -> str:
    passages = "\n".join(as_data(p) for p in pack.passages) or "none"
    return f"Facts:\n{describe_laptops(pack, laptops, names)}\n\nPassages:\n{passages}"


def run_research(
    llm: LLM, needs: str, pack: EvidencePack, laptops: list[Laptop], names: dict[str, str]
) -> tuple[ResearchOutput, Reply]:
    prompt = f"Shopper's needs:\n{needs}\n\n{_evidence_text(pack, laptops, names)}"
    return ask(llm, "research", FINDINGS_SYSTEM, prompt, ResearchOutput)


def run_fact_answer(
    llm: LLM,
    question: str,
    earlier: str,
    pack: EvidencePack,
    laptops: list[Laptop],
    names: dict[str, str],
    recommended: str = "",
) -> tuple[FactAnswerOutput, Reply]:
    if recommended:
        question += f"\n\nWe recommended the {recommended}."
    prompt = (
        f"{_evidence_text(pack, laptops, names)}\n\n"
        f"Earlier conversation:\n{earlier or 'none'}\n\nQuestion:\n{question}"
    )
    return ask(llm, "research", ANSWER_SYSTEM, prompt, FactAnswerOutput)


def to_claims(items: list[ClaimOutput]) -> list[Claim]:
    return [Claim(text=clean_text(i.text), fact_ids=clean_ids(i.fact_ids)) for i in items]


def clean_text(text: str) -> str:
    """Remove ids the model wrote into the sentence. They are kept in fact_ids."""
    text = re.sub(
        r"\s*[\[(](?:[A-Z]\d+(?:-\d+)?|[\w.-]+#\d+)(?:,\s*(?:[A-Z]\d+(?:-\d+)?|[\w.-]+#\d+))*[\])]",
        "",
        text,
    )
    return text.strip()


def clean_ids(ids: list[str]) -> list[str]:
    """Models sometimes keep the brackets around an id."""
    return list(dict.fromkeys(i.strip().strip("[]") for i in ids if i.strip()))
