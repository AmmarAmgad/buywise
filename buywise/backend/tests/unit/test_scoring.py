import pytest
from app.models import Rule, UserProfile
from app.tools.products import assess
from app.tools.scoring import Score, is_close_call, scale, score_product, score_products


def needs(**values):
    return UserProfile(category="laptop", **values)


def test_formula_by_hand(by_id):
    # HP 15-fd0082ne: speed 62.5, weight 1.6 kg, price 39,999 EGP.
    profile = needs(priorities={"speed": "high", "weight": "medium", "price": "low"})
    score = score_product(assess(by_id["fd0082ne-i5-16-512"], profile), profile)
    speed, weight, price = (62.5 - 50) / 200, (2.5 - 1.6) / 1.5, (80_000 - 39_999) / 60_000
    assert score.score == pytest.approx(100 * (3 * speed + 2 * weight + price) / 6, abs=0.06)


def test_scale_is_reversed_for_weight_and_price_and_clamped():
    assert scale("weight", 1.0) == 1 and scale("weight", 2.5) == 0
    assert scale("price", 10_000) == 1 and scale("price", 90_000) == 0
    assert scale("speed", 1_000) == 1


def test_other_candidates_do_not_change_a_score(laptops):
    profile = needs(priorities={"speed": "high", "battery": "low"})
    candidates = [assess(laptop, profile) for laptop in laptops]
    everyone = {s.variant_id: s.score for s in score_products(candidates, profile)}
    for candidate in candidates:
        alone = score_products([candidate], profile)[0]
        assert alone.score == everyone[alone.variant_id]


def test_failed_must_have_has_no_score(by_id):
    profile = needs(must_haves=[Rule(attribute="memory_gb", op=">=", value="16")])
    candidate = assess(by_id["x1504va-c5-8-512"], profile)
    assert score_product(candidate, profile).score is None


def test_missing_value_earns_nothing_and_is_reported(by_id):
    profile = needs(priorities={"weight": "high", "price": "low"})
    score = score_product(assess(by_id["ux3405ca-u7-16-512"], profile), profile)
    assert score.missing == ["weight"]
    assert score.coverage == 0.25 and not score.enough_data


def test_seventy_percent_is_enough(by_id):
    profile = needs(priorities={"speed": "high", "storage": "high", "weight": "medium"})
    score = score_product(assess(by_id["ux3405ca-u7-16-512"], profile), profile)
    assert score.coverage == 0.75 and score.enough_data


def test_disqualified_come_last_and_close_call():
    def make(value):
        return Score(
            variant_id="x", score=value, coverage=1, enough_data=True, parts={}, missing=[]
        )

    assert is_close_call([make(70.0), make(67.0)])
    assert not is_close_call([make(70.0), make(66.9)])
    assert not is_close_call([make(70.0), make(None)])
