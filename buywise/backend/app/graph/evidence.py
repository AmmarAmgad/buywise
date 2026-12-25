"""Turn catalog rows and calculations into numbered facts the agents can cite."""

from pydantic import BaseModel

from app.models import Claim, Laptop, Passage, UserProfile
from app.tools.claims import CitedFact, read_numbers
from app.tools.products import Candidate
from app.tools.requirements import LABELS
from app.tools.scoring import Score


class SourceRef(BaseModel):
    fact_id: str
    text: str
    publisher: str
    title: str = ""
    url: str = ""
    checked: str = ""
    section: str = ""
    page: int | None = None


class Finding(BaseModel):
    variant_id: str | None
    claim: Claim


class EvidencePack(BaseModel):
    candidates: list[Candidate] = []
    scores: list[Score] = []
    facts: dict[str, CitedFact] = {}
    sources: dict[str, SourceRef] = {}
    passages: list[Passage] = []
    flagged: list[Passage] = []
    findings: list[Finding] = []
    conflicts: list[str] = []
    gaps: list[str] = []

    def score_of(self, variant_id: str) -> Score | None:
        return next((s for s in self.scores if s.variant_id == variant_id), None)

    def candidate(self, variant_id: str | None) -> Candidate | None:
        return next((c for c in self.candidates if c.laptop.variant_id == variant_id), None)


def show_value(attribute: str, value: str, unit: str) -> str:
    if attribute == "storage_gb" and float(value) >= 1024:
        return f"{float(value) / 1024:g} TB"
    if attribute == "cpu_speed":
        return f"{value} samples per minute in the Blender benchmark"
    return f"{value} {unit}".strip()


def os_text(os: str) -> str:
    return os or "not clear from the store page"


def warranty_text(warranty: str, months: int | None) -> str:
    length = f"{months} months" if months else "length not stated"
    kind = {"local": "local", "international": "international"}.get(warranty, "type not stated")
    return f"{length}, {kind}"


def full_names(laptops: list[Laptop]) -> dict[str, str]:
    """Names that tell versions of one model apart."""
    names = [laptop.name for laptop in laptops]
    return {
        laptop.variant_id: laptop.name
        if names.count(laptop.name) == 1
        else f"{laptop.name} ({laptop.configuration.split(',')[0]})"
        for laptop in laptops
    }


class EvidenceBuilder:
    def __init__(self, laptops: list[Laptop]) -> None:
        self.names = full_names(laptops)
        self.pack = EvidencePack()

    def _add(
        self,
        fact_id: str,
        laptop: Laptop | None,
        text: str,
        source: SourceRef,
        prices_used: dict[str, str] | None = None,
    ) -> None:
        parts = [f.value for a in ("cpu", "gpu") for f in laptop.values(a)] if laptop else []
        self.pack.facts[fact_id] = CitedFact(
            fact_id=fact_id,
            variant_id=laptop.variant_id if laptop else None,
            text=text,
            numbers=read_numbers(text, parts),
            names=parts,
            prices_used=prices_used or {},
        )
        self.pack.sources[fact_id] = source

    def add_laptop(self, laptop: Laptop) -> None:
        name = self.names.get(laptop.variant_id, laptop.name)
        for fact in laptop.facts:
            label = LABELS.get(fact.attribute, (fact.attribute, ""))[0]
            text = f"{label}: {show_value(fact.attribute, fact.value, fact.unit)}"
            ref = SourceRef(
                fact_id=fact.fact_id,
                text=text,
                publisher=fact.publisher,
                url=fact.url,
                checked=fact.retrieved,
            )
            self._add(fact.fact_id, laptop, text, ref)
        for offer in laptop.offers:
            stock = offer.stock.replace("_", " ")
            text = (
                f"price: {offer.price_egp:,} EGP at {offer.store}, {stock}, "
                f"checked {offer.checked}{'' if offer.fresh else ' (older than 30 days)'}; "
                f"operating system: {os_text(offer.os)}; "
                f"warranty: {warranty_text(offer.warranty, offer.warranty_months)}"
            )
            ref = SourceRef(
                fact_id=offer.fact_id,
                text=text,
                publisher=offer.store,
                url=offer.url,
                checked=offer.checked,
            )
            self._add(offer.fact_id, laptop, text, ref)
        self._find_conflicts(laptop, name)

    def _find_conflicts(self, laptop: Laptop, name: str) -> None:
        for attribute in dict.fromkeys(f.attribute for f in laptop.facts):
            found = laptop.values(attribute)
            if len({f.value for f in found}) > 1:
                label = LABELS.get(attribute, (attribute, ""))[0]
                values = "; ".join(
                    f"{show_value(attribute, f.value, f.unit)} ({f.publisher}, {f.retrieved})"
                    for f in found
                )
                self.pack.conflicts.append(f"{name}: sources disagree on {label}: {values}.")
        if len({o.price_egp for o in laptop.offers}) > 1:
            prices = "; ".join(
                f"{o.price_egp:,} EGP at {o.store} (checked {o.checked})" for o in laptop.offers
            )
            self.pack.conflicts.append(f"{name}: prices differ: {prices}.")

    def add_assessment(
        self, candidates: list[Candidate], scores: list[Score], profile: UserProfile
    ) -> None:
        """Facts calculated by code, so the agents never do arithmetic."""
        self.pack.candidates = candidates
        self.pack.scores = scores
        calculated = "Calculated by BuyWise"
        limit = profile.spending_limit or 0
        limits = f"budget {profile.budget_egp or limit:,} EGP, limit {limit:,} EGP"
        for i, c in enumerate(candidates, 1):
            laptop, name = c.laptop, self.names.get(c.laptop.variant_id, c.laptop.name)

            def add(fact_id: str, text: str, *priced: Candidate, laptop: Laptop = laptop) -> None:
                self._add(
                    fact_id,
                    laptop,
                    text,
                    SourceRef(fact_id=fact_id, text=text, publisher=calculated),
                    {x.laptop.variant_id: x.offer.fact_id for x in priced if x.offer},
                )

            if c.price.difference_egp is not None:
                at = f" at {c.offer.store}" if c.offer else ""
                price = f"using its price of {c.price.price_egp:,} EGP{at}"
                add(f"B{i}", f"budget: {budget_text(c)}, {price} ({limits})", c)
            checks = c.requirements
            lines = (
                [f"meets {r}" for r in checks.passed]
                + [f"FAILS {r}" for r in checks.failed]
                + [f"can't verify {r}" for r in checks.unknown]
            )
            if lines:
                add(f"R{i}", "must-haves: " + "; ".join(lines))
            score = self.pack.score_of(laptop.variant_id)
            if score and score.score is not None:
                add(f"F{i}", f"fit score: {score.score:g} of 100")
            if score and score.missing:
                self.pack.gaps.append(
                    f"{name}: no verified value for {', '.join(score.missing)}, "
                    "so it earns 0 points for that."
                )
            for j, other in enumerate(candidates, 1):
                if i == j or not c.price.price_egp or not other.price.price_egp:
                    continue
                gap = c.price.price_egp - other.price.price_egp
                if gap:
                    word = "more" if gap > 0 else "less"
                    other_name = self.names.get(other.laptop.variant_id, other.laptop.name)
                    add(f"D{i}-{j}", f"costs {abs(gap):,} EGP {word} than {other_name}", c, other)

    def add_passages(self, safe: list[Passage], flagged: list[Passage]) -> None:
        self.pack.passages = safe
        self.pack.flagged = flagged
        for p in safe:
            self.pack.facts[p.chunk_id] = CitedFact(
                fact_id=p.chunk_id,
                text=f"{p.title} {p.text}",
                numbers=read_numbers(f"{p.title} {p.text}", []),
            )
            self.pack.sources[p.chunk_id] = SourceRef(
                fact_id=p.chunk_id,
                text=p.section,
                publisher=p.publisher,
                title=p.title,
                url=p.url,
                section=p.section,
                page=p.page,
            )


def budget_text(candidate: Candidate) -> str:
    price = candidate.price
    if price.difference_egp is None:
        return "no budget given"
    gap = abs(price.difference_egp)
    if price.status == "over_budget":
        return f"{gap:,} EGP over budget"
    if price.status == "within_flexible_budget":
        return f"{gap:,} EGP over, within your flexible limit"
    return f"{gap:,} EGP under budget" if gap else "exactly on budget"


def describe_laptops(pack: EvidencePack, laptops: list[Laptop], names: dict[str, str]) -> str:
    """The facts as numbered lines, grouped by laptop, for a prompt."""
    blocks = []
    for laptop in laptops:
        lines = [
            f"  [{fact_id}] {fact.text}"
            for fact_id, fact in pack.facts.items()
            if fact.variant_id == laptop.variant_id
        ]
        blocks.append(f"{names[laptop.variant_id]} (id: {laptop.variant_id})\n" + "\n".join(lines))
    return "\n\n".join(blocks)
