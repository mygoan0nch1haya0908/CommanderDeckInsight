from copy import deepcopy

from app.analysis.power_scorer import load_power_config, score_power
from app.models import CardData, ComboMatch, DeckEntry, ResolvedEntry, WinTurnEstimate


def win_turn(start=6):
    return WinTurnEstimate(True, start - 1, (start, start + 2), "route", "medium", "medium", 9, (), (), (), "goldfish")


def stats(mv=2.7, lands=36):
    return {"average_mana_value": mv, "land_count": lands}


def test_power_is_deterministic_and_bounded():
    first = score_power({"ramp": 8}, [], win_turn(), stats(), [], [], load_power_config())
    second = score_power({"ramp": 8}, [], win_turn(), stats(), [], [], load_power_config())
    assert first == second
    assert 1 <= first.final_score <= 10


def test_every_dimension_exposes_weight_raw_score_and_explanation():
    result = score_power({}, [], win_turn(), stats(), [], [], load_power_config())
    assert len(result.dimensions) == 15
    assert {item.key for item in result.dimensions} == set(load_power_config()["dimensions"])
    assert round(sum(item.weight for item in result.dimensions), 6) == 1
    assert all(item.weight > 0 and 0 <= item.score <= 10 and item.explanation for item in result.dimensions)


def test_weight_change_has_predictable_effect():
    base = load_power_config()
    changed = deepcopy(base)
    changed["dimensions"]["fast_mana"]["weight"] = 1.0
    normal = score_power({"fast_mana": 5}, [], win_turn(), stats(), [], [], base)
    boosted = score_power({"fast_mana": 5}, [], win_turn(), stats(), [], [], changed)
    assert boosted.final_score > normal.final_score


def test_missing_win_turn_is_not_treated_as_fast():
    unavailable = WinTurnEstimate(False, None, None, None, "unknown", "low", None, (), (), (), "none")
    result = score_power({}, [], unavailable, stats(), [], [], load_power_config())
    speed = next(item for item in result.dimensions if item.key == "win_turn")
    assert speed.score == 0
