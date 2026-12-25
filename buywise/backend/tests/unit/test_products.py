from datetime import date

import pytest
from app.models import Rule, UserProfile
from app.tools.pricing import calculate_price, price_differences
from app.tools.products import is_fresh, load_laptops, search_products
from app.tools.requirements import check_requirements


def rule(attribute, op, value):
    return Rule(attribute=attribute, op=op, value=str(value))


def profile(**values):
    return UserProfile(category="laptop", **values)


def by_status(laptops, needs):
    found = {}
    for c in search_products(laptops, needs):
        found.setdefault(c.status, []).append(c.laptop.variant_id)
    return found


def test_budget_and_must_have_filter(laptops):
    needs = profile(
        budget_egp=40_000, budget_flexible=True, must_haves=[rule("memory_gb", ">=", 16)]
    )
    found = by_status(laptops, needs)
    assert set(found["match"]) == {
        "fd0082ne-i5-16-512",
        "x1607qa-x1-16-1tb",
        "slim3-15irh10-i5-16-512",
    }
    assert "x1504va-c5-8-512" in found["fails_must_have"]
    assert found["over_budget"][0] == "slim3-15irh10-i7-16-512"


def test_matches_come_first(laptops):
    results = search_products(laptops, profile(budget_egp=36_000))
    statuses = [c.status for c in results]
    assert statuses == sorted(statuses, key=["match", "over_budget"].index)


@pytest.mark.parametrize(
    ("values", "limit"),
    [
        ({"budget_egp": 40_000}, 40_000),
        ({"budget_egp": 40_000, "budget_flexible": True}, 44_000),
        ({"budget_egp": 40_000, "budget_flexible": True, "budget_max_egp": 42_000}, 42_000),
        ({"budget_max_egp": 30_000}, 30_000),
        ({}, None),
    ],
)
def test_spending_limit(values, limit):
    assert profile(**values).spending_limit == limit


def test_price_difference_is_labelled(by_id):
    offer = by_id["slim3-15irh10-i5-16-512"].best_offer()
    assert offer.price_egp == 42_999
    hard = calculate_price(offer, profile(budget_egp=40_000))
    assert (hard.status, hard.difference_egp) == ("over_budget", 2_999)
    flexible = calculate_price(offer, profile(budget_egp=40_000, budget_flexible=True))
    assert flexible.status == "within_flexible_budget"
    assert price_differences({"a": 42_999, "b": 39_999}) == {"a": 3_000, "b": 0}


def test_old_prices_cannot_support_a_match(db):
    later = load_laptops(db, date(2027, 2, 1))
    results = search_products(later, profile(budget_egp=40_000))
    assert {c.status for c in results} == {"no_current_price"}
    assert results[0].offer is not None


def test_price_age_limit():
    assert is_fresh("2026-12-25", date(2027, 1, 24))
    assert not is_fresh("2026-12-25", date(2027, 1, 25))
    assert not is_fresh("2026-12-25", date(2026, 12, 24))


def test_out_of_stock_offer_is_not_chosen(by_id):
    laptop = by_id["slim3-15irh10-i5-16-512"].model_copy(deep=True)
    min(laptop.offers, key=lambda o: o.price_egp).stock = "out_of_stock"
    assert laptop.best_offer().price_egp == 44_999


def test_missing_spec_is_unknown_not_passed(by_id):
    laptop = by_id["ux3405ca-u7-16-512"]
    result = check_requirements(
        laptop, profile(must_haves=[rule("weight_kg", "<=", 1.5)]), laptop.best_offer()
    )
    assert result.unknown and not result.passed and not result.failed


def test_conflicting_specs_are_unknown(by_id):
    laptop = by_id["fd1052ne-u7-16-512"].model_copy(deep=True)
    other = laptop.values("weight_kg")[0].model_copy(update={"value": "1.9", "fact_id": "S999"})
    laptop.facts.append(other)
    needs = profile(must_haves=[rule("weight_kg", "<=", 1.7)])
    assert check_requirements(laptop, needs, laptop.best_offer()).unknown
    assert laptop.number("weight_kg") is None


def test_windows_must_have_picks_the_offer_with_windows(laptops):
    needs = profile(budget_egp=45_000, must_haves=[rule("os", "contains", "Windows")])
    results = {c.laptop.variant_id: c for c in search_products(laptops, needs)}
    assert results["slim3-15irh10-i5-16-512"].status == "match"
    assert results["slim3-15irh10-i5-16-512"].offer.os == "Windows 11"
    # "No Windows (DOS)" contains the word but must not pass.
    assert results["fd0082ne-i5-16-512"].status == "fails_must_have"


def test_avoided_brand_is_disqualified(laptops):
    results = search_products(laptops, profile(budget_egp=70_000, avoid=["HP"]))
    hp = [c for c in results if c.laptop.brand == "HP"]
    assert hp and all(c.status == "fails_must_have" for c in hp)


def test_rule_rejects_nonsense():
    with pytest.raises(ValueError):
        rule("memory_gb", ">=", "lots")
    with pytest.raises(ValueError):
        rule("cpu", ">=", "i5")
