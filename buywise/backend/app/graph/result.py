"""What a request returns to the interface."""

from typing import Literal

from pydantic import BaseModel

from app.agents.critic import Verdict
from app.graph.evidence import SourceRef
from app.models import Claim, UserProfile
from app.tools.claims import RemovedClaim


class Step(BaseModel):
    """One line of the "How this was decided" panel."""

    agent: str
    title: str
    details: list[str] = []
    model: str = ""
    cached: bool = False


class Cell(BaseModel):
    text: str
    fact_id: str | None = None


class Column(BaseModel):
    variant_id: str
    name: str
    configuration: str
    status: str
    chosen: bool = False
    price: Cell
    price_note: str
    url: str
    budget: str
    checks: list[str] = []
    rows: dict[str, Cell]
    score: float | None
    disqualified: bool
    strengths: list[Claim] = []
    tradeoffs: list[Claim] = []


class Decision(BaseModel):
    verdict: Verdict
    headline: str
    variant_id: str | None = None
    reasons: list[Claim] = []
    compromise: Claim | None = None
    notes: list[str] = []


class Answer(BaseModel):
    kind: Literal["question", "declined", "fact", "recommendation", "error"]
    text: str
    profile: UserProfile
    decision: Decision | None = None
    columns: list[Column] = []
    claims: list[Claim] = []
    conflicts: list[str] = []
    gaps: list[str] = []
    sources: dict[str, SourceRef] = {}
    removed: list[RemovedClaim] = []
    steps: list[Step] = []
