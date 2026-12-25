"""validate_claims: check that cited facts exist and that numbers match them."""

import re

from pydantic import BaseModel

from app.models import Claim

# "++" stops a part number such as 13420H from matching as 1342.
NUMBER = r"(?<![\w.])(\d++(?:\.\d++)?)"
UNITS = {
    "tb": "GB",
    "gb": "GB",
    "gigabytes": "GB",
    "terabyte": "GB",
    "kg": "kg",
    "kilograms": "kg",
    "wh": "Wh",
    "watt-hours": "Wh",
    "egp": "EGP",
    "hz": "Hz",
    "nits": "nits",
    "inch": "inch",
    "inches": "inch",
    '"': "inch",
    "samples": "samples/min",
    "month": "months",
    "months": "months",
    "year": "months",
    "years": "months",
}
MULTIPLIERS = {"tb": 1024, "terabyte": 1024, "year": 12, "years": 12}


class CitedFact(BaseModel):
    """What a claim may cite: the allowed numbers with their units, and the plain text."""

    fact_id: str
    variant_id: str | None = None
    text: str
    numbers: list[tuple[float, str]] = []
    # Part names of the laptop this fact is about. Their digits are not measurements.
    names: list[str] = []
    # For a calculation: the price it used for each laptop, as variant id to fact id.
    prices_used: dict[str, str] = {}


# Qualities we cannot prove. Allowed only when the cited source uses the same words.
UNPROVABLE = [
    "battery life",
    "screen quality",
    "display quality",
    "image quality",
    "build quality",
    "sound quality",
    "durable",
    "durability",
    "reliable",
    "reliability",
    "comfortable",
    "quiet",
    "excellent",
    "outstanding",
    "premium",
    "smooth",
    "future-proof",
    "best on the market",
]


class RemovedClaim(BaseModel):
    text: str
    reason: str


class ClaimCheck(BaseModel):
    kept: list[Claim]
    removed: list[RemovedClaim]


def name_variants(names: list[str]) -> list[str]:
    """Parts of a name that people use: 'IdeaPad Slim 3', 'i5-13420H', 'RTX 3050'."""
    variants = set()
    for name in names:
        words = name.split()
        for start in range(len(words)):
            for end in range(start + 1, len(words) + 1):
                short = " ".join(words[start:end])
                # A bare number is never a name, or a wrong value could hide behind it.
                if re.search(r"\d", short) and re.search(r"[a-z]", short, re.IGNORECASE):
                    variants.add(short)
    return sorted(variants, key=len, reverse=True)


def read_numbers(text: str, names: list[str]) -> list[tuple[float, str]]:
    """Numbers in a claim with their units, ignoring those inside product names."""
    for name in name_variants(names):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\bWindows 1[01]\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = re.sub(r"(\d+)\s*[x×]\s*(\d+)", r"\1 \2", text)
    units = "|".join(sorted((re.escape(u) for u in UNITS), key=len, reverse=True))
    pattern = NUMBER + rf"(?:[\s-]*({units})(?!\w))?"
    found = []
    for match in re.finditer(pattern, text, re.IGNORECASE):
        word = (match[2] or "").lower()
        found.append((float(match[1]) * MULTIPLIERS.get(word, 1), UNITS.get(word, "")))
    return found


def validate_claims(
    claims: list[Claim], facts: dict[str, CitedFact], names: list[str], about: str | None = None
) -> ClaimCheck:
    """Keep a claim only if its sources exist and contain every number it states.

    `names` are product names whose digits are not measurements.
    `about` is the laptop the claims describe. Each must cite a fact about it.
    """
    kept, removed = [], []
    for claim in claims:
        cited = [facts[i] for i in claim.fact_ids if i in facts]
        allowed = [pair for fact in cited for pair in fact.numbers]
        parts = [name for fact in cited for name in fact.names]
        sources = " ".join(fact.text for fact in cited).lower()
        opinion = next(
            (w for w in UNPROVABLE if w in claim.text.lower() and w not in sources), None
        )
        wrong = [
            number
            for number, unit in read_numbers(claim.text, [*names, *parts])
            if not any(number == n and unit in ("", u) for n, u in allowed)
        ]
        used = {v: p for fact in cited for v, p in fact.prices_used.items()}
        mixed = any(
            f.fact_id.startswith("P") and f.fact_id != used.get(f.variant_id, f.fact_id)
            for f in cited
        )
        if not claim.fact_ids:
            reason = "no source given"
        elif len(cited) != len(claim.fact_ids):
            reason = "cites a source that does not exist"
        elif about and not any(f.variant_id == about for f in cited):
            reason = "the source describes a different laptop"
        elif mixed:
            reason = "the calculation used a different store's price"
        elif opinion:
            reason = f"'{opinion}' can't be proven from the cited source"
        elif wrong:
            reason = f"{wrong[0]:g} is not in the cited source"
        else:
            kept.append(claim)
            continue
        removed.append(RemovedClaim(text=claim.text, reason=reason))
    return ClaimCheck(kept=kept, removed=removed)
