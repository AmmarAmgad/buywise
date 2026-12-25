import pytest
from app.models import Claim
from app.tools.claims import CitedFact, validate_claims

NAMES = ["Lenovo IdeaPad Slim 3 15IRH10"]
PARTS = ["Intel Core i5-13420H", "Intel Core Ultra 7 155H"]
FACTS = {
    "S1": CitedFact(
        fact_id="S1", variant_id="a", text="memory 16 GB", numbers=[(16, "GB")], names=PARTS
    ),
    "S2": CitedFact(fact_id="S2", variant_id="a", text="weight 1.59 kg", numbers=[(1.59, "kg")]),
    "S3": CitedFact(fact_id="S3", variant_id="b", text="storage 1 TB", numbers=[(1024, "GB")]),
    "P1": CitedFact(fact_id="P1", variant_id="a", text="price", numbers=[(42999, "EGP")]),
    "S4": CitedFact(
        fact_id="S4", variant_id="a", text="1920x1200", numbers=[(1920, ""), (1200, "")]
    ),
    "P2": CitedFact(fact_id="P2", variant_id="a", text="warranty", numbers=[(24, "months")]),
}


def check(text, *ids, about=None):
    result = validate_claims([Claim(text=text, fact_ids=list(ids))], FACTS, NAMES, about)
    return result.removed[0].reason if result.removed else None


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("It has 16 GB of memory.", ["S1"]),
        ("It has 16GB of memory and weighs 1.59kg.", ["S1", "S2"]),
        ("It costs 42,999 EGP.", ["P1"]),
        ("It has 1 TB of storage.", ["S3"]),
        ("The IdeaPad Slim 3 15IRH10 has a Core i5-13420H and 16 GB.", ["S1"]),
        ("The Ultra 7 155H model has 16 GB.", ["S1"]),
        ("The resolution is 1920 x 1200.", ["S4"]),
        ("The resolution is 1920x1200.", ["S4"]),
        ("A 2-year warranty.", ["P2"]),
        ("It runs Windows 11 with 16 GB.", ["S1"]),
    ],
)
def test_supported_claims_are_kept(text, ids):
    assert check(text, *ids) is None


@pytest.mark.parametrize(
    ("text", "ids", "reason"),
    [
        ("It has 32 GB of memory.", ["S1"], "32 is not in the cited source"),
        ("It weighs 16 kg.", ["S1"], "16 is not in the cited source"),
        ("It has 16 GB and lasts 12 hours.", ["S1"], "12 is not in the cited source"),
        ("It costs 41,999 EGP.", ["P1"], "41999 is not in the cited source"),
        ("It has a 144Hz screen.", ["S1"], "144 is not in the cited source"),
        ("Great laptop.", [], "no source given"),
        ("Long battery life.", ["S1"], "'battery life' can't be proven from the cited source"),
        ("It has 16 GB.", ["S1", "S77"], "cites a source that does not exist"),
        ("The resolution is 2560x1600.", ["S4"], "2560 is not in the cited source"),
        ("It uses an i7-13620H.", ["S1"], "13620 is not in the cited source"),
    ],
)
def test_unsupported_claims_are_removed(text, ids, reason):
    assert check(text, *ids) == reason


def test_claim_must_cite_the_laptop_it_describes():
    assert check("It has 1 TB.", "S3", about="a") == "the source describes a different laptop"
    assert check("It has 1 TB.", "S3", about="b") is None
