"""check_requirements: test must-haves and things to avoid."""

from pydantic import BaseModel

from app.models import TEXT_ATTRIBUTES, Laptop, Offer, Rule, UserProfile


class RequirementResult(BaseModel):
    passed: list[str] = []
    failed: list[str] = []
    unknown: list[str] = []


LABELS = {
    "memory_gb": ("memory", "GB"),
    "storage_gb": ("storage", "GB"),
    "weight_kg": ("weight", "kg"),
    "battery_wh": ("battery capacity", "Wh"),
    "screen_inches": ("screen size", "inches"),
    "cpu_speed": ("processor speed", "samples per minute"),
    "refresh_hz": ("refresh rate", "Hz"),
    "brightness_nits": ("screen brightness", "nits"),
    "os": ("operating system", ""),
    "cpu": ("processor", ""),
    "gpu": ("graphics", ""),
    "panel": ("screen panel", ""),
}
OPERATORS = {">=": "at least", "<=": "at most", "==": "exactly", "contains": "includes"}


def describe(rule: Rule) -> str:
    label, unit = LABELS.get(rule.attribute, (rule.attribute, ""))
    return f"{label} {OPERATORS[rule.op]} {rule.value} {unit}".strip()


def _actual_values(laptop: Laptop, offer: Offer | None, attribute: str) -> list[str]:
    if attribute == "brand":
        return [laptop.brand]
    if attribute == "os":
        return [offer.os] if offer and offer.os else []
    if attribute == "warranty":
        return [offer.warranty] if offer and offer.warranty != "unknown" else []
    return [f.value for f in laptop.values(attribute)]


def _passes(rule: Rule, actual: str) -> bool:
    if rule.attribute in TEXT_ATTRIBUTES:
        wanted, found = rule.value.lower().strip(), actual.lower()
        if rule.attribute == "os" and found.startswith("no windows"):
            return "windows" not in wanted and wanted in found
        return wanted == found if rule.op == "==" else wanted in found
    wanted, found = float(rule.value), float(actual)
    return {">=": found >= wanted, "<=": found <= wanted, "==": found == wanted}[rule.op]


def check_requirements(
    laptop: Laptop, profile: UserProfile, offer: Offer | None
) -> RequirementResult:
    result = RequirementResult()
    for rule in profile.must_haves:
        outcomes = {_passes(rule, v) for v in _actual_values(laptop, offer, rule.attribute)}
        # No value, or sources that disagree about the outcome, cannot be verified.
        if len(outcomes) != 1:
            result.unknown.append(describe(rule))
        elif outcomes.pop():
            result.passed.append(describe(rule))
        else:
            result.failed.append(describe(rule))
    described = " ".join(
        [laptop.name, laptop.configuration, *(f.value for f in laptop.facts if not f.unit)]
    ).lower()
    for item in profile.avoid:
        if item.strip() and item.strip().lower() in described:
            result.failed.append(f"avoid {item.strip()}")
    return result
