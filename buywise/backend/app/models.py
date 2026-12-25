"""Objects the agents and tools pass to each other."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Category = Literal["laptop"]
Criterion = Literal["speed", "weight", "storage", "battery", "screen", "memory", "price"]
Importance = Literal["high", "medium", "low"]
RuleAttribute = Literal[
    "memory_gb",
    "storage_gb",
    "weight_kg",
    "battery_wh",
    "screen_inches",
    "cpu_speed",
    "refresh_hz",
    "brightness_nits",
    "brand",
    "cpu",
    "gpu",
    "panel",
    "resolution",
    "os",
    "warranty",
]
TEXT_ATTRIBUTES = {"brand", "cpu", "gpu", "panel", "resolution", "os", "warranty"}


class Rule(BaseModel):
    """One must-have, such as memory_gb >= 16 or os contains Windows."""

    attribute: RuleAttribute
    op: Literal[">=", "<=", "==", "contains"]
    value: str

    @model_validator(mode="after")
    def check_operator(self) -> "Rule":
        if self.attribute in TEXT_ATTRIBUTES:
            if self.op not in ("==", "contains"):
                raise ValueError(f"{self.attribute} is text, so use == or contains")
        else:
            if self.op == "contains":
                raise ValueError(f"{self.attribute} is a number")
            float(self.value)
        return self


class UserProfile(BaseModel):
    category: Category | None = None
    budget_egp: int | None = Field(default=None, gt=0)
    budget_flexible: bool = False
    budget_max_egp: int | None = Field(default=None, gt=0)
    uses: list[str] = []
    must_haves: list[Rule] = []
    priorities: dict[Criterion, Importance] = {}
    avoid: list[str] = []

    @property
    def spending_limit(self) -> int | None:
        """The stated maximum, else the budget plus 10% if it is flexible."""
        if self.budget_egp is None:
            return self.budget_max_egp
        if self.budget_max_egp:
            return max(self.budget_max_egp, self.budget_egp)
        return round(self.budget_egp * 1.1) if self.budget_flexible else self.budget_egp


class Fact(BaseModel):
    """One sourced value. Claims cite facts by id."""

    fact_id: str
    variant_id: str
    attribute: str
    value: str
    unit: str = ""
    source_id: str
    publisher: str
    url: str
    retrieved: str


class Offer(BaseModel):
    fact_id: str
    store: str
    price_egp: int
    stock: str
    warranty: str
    warranty_months: int | None
    os: str
    url: str
    checked: str
    fresh: bool


class Laptop(BaseModel):
    variant_id: str
    product_id: str
    brand: str
    model: str
    configuration: str
    facts: list[Fact]
    offers: list[Offer]

    @property
    def name(self) -> str:
        return f"{self.brand} {self.model}"

    def values(self, attribute: str) -> list[Fact]:
        return [f for f in self.facts if f.attribute == attribute]

    def number(self, attribute: str) -> float | None:
        """The value, or None if it is missing or the sources disagree."""
        found = {float(f.value) for f in self.values(attribute)}
        return found.pop() if len(found) == 1 else None

    def best_offer(self, os: str | None = None) -> Offer | None:
        """Lowest in-stock price checked recently, else the lowest price we have."""
        offers = [o for o in self.offers if os is None or os.lower() in o.os.lower()]
        current = [o for o in offers if o.fresh and o.stock == "in_stock"]
        return min(current or offers, key=lambda o: o.price_egp, default=None)


class Passage(BaseModel):
    chunk_id: str
    source_id: str
    product_id: str | None
    title: str
    publisher: str
    url: str
    section: str
    page: int | None
    text: str
    distance: float


class Claim(BaseModel):
    text: str
    fact_ids: list[str] = []
