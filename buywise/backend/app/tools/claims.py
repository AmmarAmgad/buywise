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


class RemovedClaim(BaseModel):
    text: str
    reason: str


class ClaimCheck(BaseModel):
    kept: list[Claim]
    removed: list[RemovedClaim]


def name_variants(names: list[str]) -> list[str]:
    """Short forms people use: 'Intel Core i5-13420H' is also 'Core i5-13420H'."""
    variants = set()
    for name in names:
        words = name.split()
        for start in range(len(words)):
            short = " ".join(words[start:])
            # A bare number is never a name, or a wrong value could hide behind it.
            if re.search(r"\d", short) and re.search(r"[a-z]", short, re.IGNORECASE):
                variants.add(short)
    return sorted(variants, key=len, reverse=True)


def _claim_numbers(text: str, names: list[str]) -> list[tuple[float, str]]:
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

    `names` are product and part names whose digits are not measurements.
    `about` is the laptop the claims describe. Each must cite a fact about it.
    """
    kept, removed = [], []
    for claim in claims:
        cited = [facts[i] for i in claim.fact_ids if i in facts]
        allowed = [pair for fact in cited for pair in fact.numbers]
        wrong = [
            number
            for number, unit in _claim_numbers(claim.text, names)
            if not any(number == n and unit in ("", u) for n, u in allowed)
        ]
        if not claim.fact_ids:
            reason = "no source given"
        elif len(cited) != len(claim.fact_ids):
            reason = "cites a source that does not exist"
        elif about and not any(f.variant_id == about for f in cited):
            reason = "the source describes a different laptop"
        elif wrong:
            reason = f"{wrong[0]:g} is not in the cited source"
        else:
            kept.append(claim)
            continue
        removed.append(RemovedClaim(text=claim.text, reason=reason))
    return ClaimCheck(kept=kept, removed=removed)
