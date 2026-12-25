"""score_products: a fit score for the shopper's needs, not a product rating.

score = 100 x sum(weight x value) / sum(weight)

Each value is scaled from 0 to 1 between fixed limits, so adding a laptop never changes
the score of another one. A missing value earns 0 and is reported.
"""

from pydantic import BaseModel

from app.models import Criterion, Importance, UserProfile
from app.tools.products import Candidate

WEIGHTS: dict[Importance, int] = {"high": 3, "medium": 2, "low": 1}
# Used when the shopper gives no priorities.
DEFAULT_PRIORITIES: dict[Criterion, Importance] = {"speed": "medium", "price": "medium"}

# criterion: (attribute, worst value, best value). Lower is better for weight and price.
LIMITS: dict[Criterion, tuple[str, float, float]] = {
    "speed": ("cpu_speed", 50, 250),
    "weight": ("weight_kg", 2.5, 1.0),
    "storage": ("storage_gb", 256, 1024),
    "battery": ("battery_wh", 40, 80),
    "screen": ("screen_inches", 13, 17),
    "memory": ("memory_gb", 8, 32),
    "price": ("price_egp", 80_000, 20_000),
}
MIN_COVERAGE = 0.7
CLOSE_CALL = 3.0


class Score(BaseModel):
    variant_id: str
    # None when a failed must-have disqualifies the laptop.
    score: float | None
    coverage: float
    enough_data: bool
    parts: dict[Criterion, float | None]
    missing: list[Criterion]


def scale(criterion: Criterion, value: float) -> float:
    _, worst, best = LIMITS[criterion]
    return min(1.0, max(0.0, (value - worst) / (best - worst)))


def score_product(candidate: Candidate, profile: UserProfile) -> Score:
    priorities = profile.priorities or DEFAULT_PRIORITIES
    parts: dict[Criterion, float | None] = {}
    for criterion in priorities:
        attribute = LIMITS[criterion][0]
        value = (
            candidate.price.price_egp
            if attribute == "price_egp"
            else candidate.laptop.number(attribute)
        )
        parts[criterion] = None if value is None else round(scale(criterion, value), 4)
    total = sum(WEIGHTS[i] for i in priorities.values())
    known = sum(WEIGHTS[priorities[c]] for c, v in parts.items() if v is not None)
    points = sum(WEIGHTS[priorities[c]] * v for c, v in parts.items() if v is not None)
    return Score(
        variant_id=candidate.laptop.variant_id,
        score=None if candidate.requirements.failed else round(100 * points / total, 1),
        coverage=round(known / total, 3),
        enough_data=known / total >= MIN_COVERAGE,
        parts=parts,
        missing=[c for c, v in parts.items() if v is None],
    )


def score_products(candidates: list[Candidate], profile: UserProfile) -> list[Score]:
    """Scores from best to worst. Disqualified laptops come last."""
    scores = [score_product(c, profile) for c in candidates]
    return sorted(scores, key=lambda s: -1 if s.score is None else s.score, reverse=True)


def is_close_call(scores: list[Score]) -> bool:
    ranked = [s.score for s in scores if s.score is not None]
    return len(ranked) > 1 and round(ranked[0] - ranked[1], 1) <= CLOSE_CALL
