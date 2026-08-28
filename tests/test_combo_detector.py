from app.analysis.combo_detector import detect_combos, load_combo_config
from app.models import CardData, DeckEntry, ResolvedEntry


def entry(name):
    return ResolvedEntry(DeckEntry(name, 1), CardData(name, 1, (), "Artifact"))


def test_detects_complete_two_card_infinite_combo():
    complete, near = detect_combos([entry("Exquisite Blood"), entry("Sanguine Bond")], [], load_combo_config())
    combo = next(item for item in complete if item.combo_id == "exquisite_blood_sanguine_bond")
    assert combo.is_infinite and combo.wins_directly
    assert not combo.missing_cards
    assert not near


def test_reports_one_missing_component():
    complete, near = detect_combos([entry("Isochron Scepter")], [], load_combo_config())
    assert not [item for item in complete if item.combo_id == "isochron_dramatic_reversal"]
    combo = next(item for item in near if item.combo_id == "isochron_dramatic_reversal")
    assert combo.missing_cards == ("Dramatic Reversal",)


def test_commander_must_be_in_command_zone_when_required():
    config = load_combo_config()
    complete, _ = detect_combos([entry("Impact Tremors")], [entry("Krenko, Mob Boss")], config)
    combo = next(item for item in complete if item.combo_id == "krenko_impact_tremors")
    assert combo.commander_participates

    complete_without_commander, _ = detect_combos([entry("Krenko, Mob Boss"), entry("Impact Tremors")], [], config)
    assert not [item for item in complete_without_commander if item.combo_id == "krenko_impact_tremors"]


def test_three_card_combo_is_supported():
    config = {"combos": [{
        "id": "three", "name": "Three Cards", "category": "direct_win",
        "required_cards": ["A", "B", "C"], "requires_commander": False,
        "component_count": 3, "total_mana": 6, "colors": ["U"], "zones": ["battlefield"],
        "prerequisites": [], "is_infinite": False, "wins_directly": True,
        "win_method": "win", "description": "test", "earliest_turn": 4, "confidence": "high"
    }]}
    complete, _ = detect_combos([entry("A"), entry("B"), entry("C")], [], config)
    assert complete[0].required_cards == ("A", "B", "C")


def test_synergy_is_not_reported_as_infinite():
    complete, _ = detect_combos([entry("Impact Tremors")], [entry("Krenko, Mob Boss")], load_combo_config())
    combo = next(item for item in complete if item.category == "synergy")
    assert not combo.is_infinite
    assert not combo.wins_directly


def test_alternate_win_condition_is_distinct():
    complete, _ = detect_combos([entry("Approach of the Second Sun")], [], load_combo_config())
    assert complete[0].category == "alternate_win"
