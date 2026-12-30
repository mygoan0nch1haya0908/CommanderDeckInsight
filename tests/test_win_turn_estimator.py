from dataclasses import replace

from app.analysis.combo_detector import detect_combos, load_combo_config
from app.analysis.win_turn_estimator import estimate_win_turn, load_win_turn_config
from app.models import CardData, ComboMatch, DeckEntry, ResolvedEntry


def entry(name, mv=1, type_line="Artifact", text=""):
    return ResolvedEntry(DeckEntry(name, 1), CardData(name, mv, (), type_line, oracle_text=text))


def combo(name="Win", cards=("A", "B"), mana=4, earliest=3, wins=True, prerequisites=()):
    return ComboMatch("test", name, "direct_win", tuple(cards), tuple(cards), (), False, mana, ("U",),
                      ("hand",), tuple(prerequisites), False, wins, "win", "test", earliest, "high", "complete")


def estimate(routes, tags=None, stats=None, deck=None, commanders=None):
    return estimate_win_turn(routes, tags or {}, stats or {"average_mana_value": 2.5, "land_count": 36},
                             deck or [], commanders or [], load_win_turn_config())


def test_low_cost_two_card_combo_is_faster_than_high_cost_three_card_combo():
    low = estimate([combo(mana=3, earliest=2)])
    high = estimate([combo(cards=("A", "B", "C"), mana=12, earliest=6)])
    assert low.expected_range[0] < high.expected_range[0]


def test_more_tutors_cannot_make_estimate_slower():
    normal = estimate([combo()])
    tutored = estimate([combo()], {"tutor": 4})
    assert tutored.expected_range[0] <= normal.expected_range[0]


def test_fast_mana_cannot_make_fastest_theoretical_turn_later():
    normal = estimate([combo(earliest=2)])
    accelerated = estimate([combo(earliest=2)], {"fast_mana": 3})
    assert accelerated.fastest_turn <= normal.fastest_turn


def test_no_reliable_win_condition_has_no_invented_number():
    result = estimate([])
    assert not result.available
    assert result.fastest_turn is None
    assert "无法可靠估算" in result.message


def test_same_input_is_deterministic_and_explained():
    first = estimate([combo()], {"card_draw": 9})
    second = estimate([combo()], {"card_draw": 9})
    assert first == second
    assert first.expected_range and first.primary_route and first.adjustments
    assert first.confidence in {"low", "medium", "high"}


def test_estimate_never_precedes_theoretical_turn():
    result = estimate([combo(earliest=7)], {"fast_mana": 20, "tutor": 20, "card_draw": 20, "card_selection": 20})
    assert result.expected_range[0] >= 7


def test_synergy_without_direct_win_is_not_a_reliable_route():
    result = estimate([replace(combo(), category="synergy", wins_directly=False)])
    assert not result.available


def test_more_support_cannot_reduce_confidence_of_a_medium_confidence_route():
    route = replace(combo(), confidence="medium")
    assert estimate([route], {"card_draw": 4}).confidence == "medium"
    assert estimate([route], {"card_draw": 9}).confidence == "medium"
