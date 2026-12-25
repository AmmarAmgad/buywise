"""Read the catalog CSV files and check them before anything uses them.

Run `python -m app.data.catalog` from the backend folder to validate the data.
"""

import csv
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app.config import DATA_DIR

CATEGORIES = {"laptop"}
STOCK = {"in_stock", "out_of_stock", "unknown"}
WARRANTY = {"local", "international", "unknown"}
SOURCE_TYPES = {"manufacturer", "store", "benchmark"}

# attribute: (unit, lowest and highest believable value). None means free text.
ATTRIBUTES: dict[str, tuple[str, tuple[float, float] | None]] = {
    "cpu": ("", None),
    "cpu_speed": ("samples/min", (10, 2000)),
    "memory_gb": ("GB", (4, 256)),
    "storage_gb": ("GB", (64, 16384)),
    "gpu": ("", None),
    "screen_inches": ("inch", (10, 19)),
    "resolution": ("", None),
    "panel": ("", None),
    "refresh_hz": ("Hz", (30, 600)),
    "brightness_nits": ("nits", (100, 3000)),
    "weight_kg": ("kg", (0.7, 5)),
    "battery_wh": ("Wh", (20, 100)),
}
REQUIRED = {"cpu", "memory_gb", "storage_gb"}

FILES = {
    "products": "products/products.csv",
    "variants": "products/variants.csv",
    "sources": "products/sources.csv",
    "specs": "products/specs.csv",
    "offers": "offers/offers.csv",
}


@dataclass
class Catalog:
    products: list[dict]
    variants: list[dict]
    sources: list[dict]
    specs: list[dict]
    offers: list[dict]
    documents: dict[str, str] = field(default_factory=dict)


def read_catalog(data_dir: Path = DATA_DIR) -> Catalog:
    tables = {}
    for name, path in FILES.items():
        with open(data_dir / path, encoding="utf-8", newline="") as file:
            tables[name] = list(csv.DictReader(file))
    documents = {
        path.stem: path.read_text(encoding="utf-8")
        for path in sorted((data_dir / "documents").glob("*.md"))
    }
    return Catalog(**tables, documents=documents)


def numbers_in(text: str) -> set[float]:
    """Numbers in a text. Thousands separators are removed: '42,999' is 42999."""
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}


def _valid_date(value: str) -> bool:
    try:
        return date.fromisoformat(value) <= date.today()
    except ValueError:
        return False


def _duplicates(values: list) -> set:
    return {v for v in values if values.count(v) > 1}


def _value_matches_quote(attribute: str, value: str, quote: str) -> bool:
    if ATTRIBUTES[attribute][1] is not None:
        number = float(value)
        found = numbers_in(quote)
        # Sources write 1 TB where the catalog stores 1024 GB.
        in_terabytes = attribute == "storage_gb" and "TB" in quote and number / 1024 in found
        return number in found or in_terabytes
    if attribute == "panel":
        return value.lower() in quote.lower()
    # Names differ in spelling ("Core™ i5" and "Core i5"), so compare their numbers.
    return numbers_in(value) <= numbers_in(quote)


def validate(catalog: Catalog) -> list[str]:
    """Return every problem found. An empty list means the data can be used."""
    errors: list[str] = []
    products = {p["product_id"] for p in catalog.products}
    variants = {v["variant_id"] for v in catalog.variants}
    sources = {s["source_id"] for s in catalog.sources}

    for name, rows, key in (
        ("product", catalog.products, "product_id"),
        ("variant", catalog.variants, "variant_id"),
        ("source", catalog.sources, "source_id"),
    ):
        errors += [f"{name} id used twice: {d}" for d in _duplicates([r[key] for r in rows])]

    for p in catalog.products:
        if p["category"] not in CATEGORIES:
            errors.append(f"product {p['product_id']}: unknown category {p['category']}")

    for v in catalog.variants:
        if v["product_id"] not in products:
            errors.append(f"variant {v['variant_id']}: unknown product {v['product_id']}")

    for s in catalog.sources:
        label = f"source {s['source_id']}"
        if not s["url"].startswith("https://"):
            errors.append(f"{label}: the url must start with https://")
        if not _valid_date(s["retrieved"]):
            errors.append(f"{label}: bad or future date {s['retrieved']}")
        if s["type"] not in SOURCE_TYPES:
            errors.append(f"{label}: unknown type {s['type']}")
        if s["product_id"] and s["product_id"] not in products:
            errors.append(f"{label}: unknown product {s['product_id']}")
        if s["source_id"] not in catalog.documents:
            errors.append(f"{label}: no document file")
    errors += [f"document {d} has no source row" for d in catalog.documents if d not in sources]

    seen = [(s["variant_id"], s["attribute"], s["source_id"]) for s in catalog.specs]
    errors += [f"spec given twice: {d}" for d in _duplicates(seen)]
    for s in catalog.specs:
        label = f"spec {s['variant_id']} {s['attribute']}"
        if s["variant_id"] not in variants:
            errors.append(f"{label}: unknown variant")
        if s["attribute"] not in ATTRIBUTES:
            errors.append(f"{label}: unknown attribute")
            continue
        unit, limits = ATTRIBUTES[s["attribute"]]
        if s["unit"] != unit:
            errors.append(f"{label}: unit is '{s['unit']}', expected '{unit}'")
        if limits:
            try:
                in_range = limits[0] <= float(s["value"]) <= limits[1]
            except ValueError:
                in_range = False
            if not in_range:
                errors.append(f"{label}: {s['value']} is not a believable number")
                continue
        if not s["value"]:
            errors.append(f"{label}: empty value. Remove the row if it can't be verified")
        if not s["quote"] or s["quote"] not in catalog.documents.get(s["source_id"], ""):
            errors.append(f"{label}: the quote is not in {s['source_id']}")
        elif not _value_matches_quote(s["attribute"], s["value"], s["quote"]):
            errors.append(f"{label}: {s['value']} does not match the quote '{s['quote']}'")

    for v in variants:
        present = {s["attribute"] for s in catalog.specs if s["variant_id"] == v}
        for missing in sorted(REQUIRED - present):
            errors.append(f"variant {v}: {missing} is required")

    for o in catalog.offers:
        label = f"offer {o['variant_id']} at {o['store']}"
        if o["variant_id"] not in variants:
            errors.append(f"{label}: unknown variant")
        if o["stock"] not in STOCK:
            errors.append(f"{label}: unknown stock value {o['stock']}")
        if o["warranty"] not in WARRANTY:
            errors.append(f"{label}: unknown warranty value {o['warranty']}")
        if o["warranty_months"] and not o["warranty_months"].isdigit():
            errors.append(f"{label}: warranty_months must be a whole number")
        if not o["url"].startswith("https://"):
            errors.append(f"{label}: the url must start with https://")
        if not _valid_date(o["checked"]):
            errors.append(f"{label}: bad or future date {o['checked']}")
        if not o["price_egp"].isdigit() or not 5_000 <= int(o["price_egp"]) <= 500_000:
            errors.append(f"{label}: {o['price_egp']} is not a believable price")
            continue
        expected = f"Price when checked on {o['checked']}: {int(o['price_egp']):,} EGP."
        if expected not in catalog.documents.get(o["source_id"], ""):
            errors.append(f"{label}: '{expected}' is not in {o['source_id']}")
    return errors


def missing_values(catalog: Catalog) -> list[str]:
    """Values left empty because no source confirms them."""
    gaps = []
    for v in catalog.variants:
        present = {s["attribute"] for s in catalog.specs if s["variant_id"] == v["variant_id"]}
        absent = [a for a in ATTRIBUTES if a not in present]
        if absent:
            gaps.append(f"{v['variant_id']}: {', '.join(absent)}")
    return gaps


if __name__ == "__main__":
    data = read_catalog()
    problems = validate(data)
    for problem in problems:
        print("ERROR", problem)
    print(
        f"{len(data.variants)} laptops, {len(data.specs)} specs, {len(data.offers)} offers, "
        f"{len(data.sources)} sources, {len(problems)} errors"
    )
    print("Left empty because no source confirms them:")
    for gap in missing_values(data):
        print(" ", gap)
    sys.exit(1 if problems else 0)
