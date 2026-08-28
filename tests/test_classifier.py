from copy import deepcopy

from app.analysis.classifier import classify_card, classify_entries, load_tag_config
from app.models import CardData, DeckEntry, ResolvedEntry


def card(name="Test Card", text="", type_line="Instant", mana_cost="{1}"):
    return CardData(name, 1, (), type_line, oracle_text=text, mana_cost=mana_cost)


def test_one_card_can_receive_multiple_tags():
    config = load_tag_config()
    tags = classify_card(card(text="Scry 2, then draw two cards."), config)
    assert {tag.key for tag in tags} == {"card_draw", "card_selection"}


def test_oracle_text_rule_includes_reason_and_source():
    tags = classify_card(card(text="Counter target spell."), load_tag_config())
    assert tags[0].key == "counterspell"
    assert tags[0].confidence == "high"
    assert tags[0].evidence[0].source == "rule:counter_spell"
    assert "反击" in tags[0].evidence[0].reason


def test_curated_list_can_add_and_remove_tags():
    config = deepcopy(load_tag_config())
    config["curated_cards"]["test card"] = {
        "add": [{"tag": "fast_mana", "reason": "人工确认。", "confidence": "high"}],
        "remove": ["ramp"],
    }
    tags = classify_card(card(text="Add one mana."), config)
    assert {tag.key for tag in tags} == {"fast_mana"}
    assert tags[0].evidence[0].source == "curated"


def test_double_faced_oracle_text_is_classified():
    double_faced = card(
        name="Front // Back",
        text="Front ability.\nCreate two 1/1 white Soldier creature tokens.",
        type_line="Creature // Sorcery",
    )
    assert "token_generation" in {tag.key for tag in classify_card(double_faced, load_tag_config())}


def test_uncertain_rule_keeps_medium_confidence():
    tags = classify_card(card(text="Target creature gains hexproof until end of turn."), load_tag_config())
    protection = next(tag for tag in tags if tag.key == "protection")
    assert protection.confidence == "medium"


def test_entry_summary_counts_quantities():
    entry = ResolvedEntry(DeckEntry("Sol Ring", 2), card(name="Sol Ring", text="{T}: Add {C}{C}.", type_line="Artifact"))
    classifications, counts = classify_entries([entry], load_tag_config())
    assert len(classifications) == 1
    assert counts["ramp"] == 2
    assert counts["fast_mana"] == 2


def test_config_contains_all_phase_two_tags():
    expected = {
        "ramp", "fast_mana", "card_draw", "card_selection", "tutor", "targeted_removal",
        "board_wipe", "counterspell", "protection", "recursion", "graveyard_interaction",
        "token_generation", "sacrifice_outlet", "mana_sink", "cost_reduction", "stax",
        "extra_turns", "mass_land_destruction", "forced_discard", "theft", "alternate_win_condition",
    }
    assert set(load_tag_config()["tags"]) == expected


def test_land_mana_ability_is_not_misclassified_as_ramp():
    mountain = card(name="Mountain", text="{T}: Add {R}.", type_line="Basic Land — Mountain", mana_cost="")
    assert "ramp" not in {tag.key for tag in classify_card(mountain, load_tag_config())}
