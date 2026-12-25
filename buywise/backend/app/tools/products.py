"""search_products: load laptops and filter them by the shopper's needs."""

import sqlite3
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.config import PRICE_MAX_AGE_DAYS
from app.models import Fact, Laptop, Offer, UserProfile
from app.tools.pricing import PriceCheck, calculate_price
from app.tools.requirements import RequirementResult, check_requirements


class Candidate(BaseModel):
    laptop: Laptop
    offer: Offer | None
    price: PriceCheck
    requirements: RequirementResult
    status: Literal["match", "unverified", "over_budget", "fails_must_have", "no_current_price"]


def is_fresh(checked: str, today: date) -> bool:
    return 0 <= (today - date.fromisoformat(checked)).days <= PRICE_MAX_AGE_DAYS


def load_laptops(connection: sqlite3.Connection, today: date) -> list[Laptop]:
    facts: dict[str, list[Fact]] = {}
    for row in connection.execute("SELECT * FROM specs JOIN sources USING (source_id)"):
        fact = Fact(**{**dict(row), "fact_id": f"S{row['spec_id']}"})
        facts.setdefault(row["variant_id"], []).append(fact)
    offers: dict[str, list[Offer]] = {}
    for row in connection.execute("SELECT * FROM offers"):
        offer = Offer(
            **{**dict(row), "fact_id": f"P{row['offer_id']}"},
            fresh=is_fresh(row["checked"], today),
        )
        offers.setdefault(row["variant_id"], []).append(offer)
    return [
        Laptop(
            variant_id=row["variant_id"],
            product_id=row["product_id"],
            brand=row["brand"],
            model=row["model"],
            configuration=row["name"],
            facts=facts.get(row["variant_id"], []),
            offers=offers.get(row["variant_id"], []),
        )
        for row in connection.execute("SELECT * FROM variants JOIN products USING (product_id)")
    ]


def assess(laptop: Laptop, profile: UserProfile) -> Candidate:
    """Check one laptop against the budget and the must-haves."""
    os_rule = next((r.value for r in profile.must_haves if r.attribute == "os"), None)
    offer = laptop.best_offer(os_rule) or laptop.best_offer()
    price = calculate_price(offer, profile)
    requirements = check_requirements(laptop, profile, offer)
    if requirements.failed:
        status = "fails_must_have"
    elif not price.current:
        status = "no_current_price"
    elif price.status == "over_budget":
        status = "over_budget"
    elif requirements.unknown:
        status = "unverified"
    else:
        status = "match"
    return Candidate(
        laptop=laptop, offer=offer, price=price, requirements=requirements, status=status
    )


def search_products(laptops: list[Laptop], profile: UserProfile) -> list[Candidate]:
    """Every laptop with its status, usable matches first, then the nearest misses."""
    order = ["match", "unverified", "over_budget", "no_current_price", "fails_must_have"]

    def distance(candidate: Candidate) -> tuple[int, int]:
        price = candidate.offer.price_egp if candidate.offer else 0
        limit = profile.spending_limit
        gap = abs(price - limit) if limit else price
        return order.index(candidate.status), gap

    return sorted((assess(laptop, profile) for laptop in laptops), key=distance)
