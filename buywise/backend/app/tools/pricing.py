"""calculate_price: compare a price with the budget."""

from typing import Literal

from pydantic import BaseModel

from app.models import Offer, UserProfile


class PriceCheck(BaseModel):
    price_egp: int | None
    # Positive means over the budget, negative means under it.
    difference_egp: int | None
    status: Literal["within_budget", "within_flexible_budget", "over_budget", "unknown"]
    # In stock and checked recently enough to support a "Buy" verdict.
    current: bool


def calculate_price(offer: Offer | None, profile: UserProfile) -> PriceCheck:
    if offer is None:
        return PriceCheck(price_egp=None, difference_egp=None, status="unknown", current=False)
    current = offer.fresh and offer.stock == "in_stock"
    limit = profile.spending_limit
    if limit is None:
        return PriceCheck(
            price_egp=offer.price_egp, difference_egp=None, status="unknown", current=current
        )
    budget = profile.budget_egp or limit
    if offer.price_egp <= budget:
        status = "within_budget"
    elif offer.price_egp <= limit:
        status = "within_flexible_budget"
    else:
        status = "over_budget"
    return PriceCheck(
        price_egp=offer.price_egp,
        difference_egp=offer.price_egp - budget,
        status=status,
        current=current,
    )


def price_differences(prices: dict[str, int]) -> dict[str, int]:
    """How much more each laptop costs than the cheapest one."""
    lowest = min(prices.values(), default=0)
    return {name: price - lowest for name, price in prices.items()}
