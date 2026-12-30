from dataclasses import replace

import pytest

from app.analysis.classifier import classify_entries, load_tag_config
from app.analysis.combo_detector import detect_combos, load_combo_config
from app.analysis.tutors import analyze_tutors, load_tutor_config
from app.models import CardData, DeckEntry, ResolvedEntry


def card(name, kind="Sorcery", mv=2, text="", quantity=1):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, mv, (), kind, text))


ORACLE = card("Thassa's Oracle", "Creature — Merfolk Wizard")
PACT = card("Demonic Consultation", "Instant", 1)


def search(name="Search", scope="a card", destination="into your hand", **kwargs):
    return card(name, text=f"Search your library for {scope}, put it {destination}, then shuffle.", **kwargs)


def analyze(deck, commanders=None):
    commanders = commanders or []
    tags, _ = classify_entries(commanders + deck, load_tag_config())
    complete, _ = detect_combos(deck, commanders, load_combo_config())
    return analyze_tutors(deck, commanders, tags, complete, load_tutor_config())


@pytest.mark.parametrize("scope", [
    "a basic land card", "up to two basic land cards", "a Forest card",
    "a Plains or Island card", "a basic Swamp or Mountain card", "a nonbasic land card",
])
def test_land_search_is_not_tutor_density_or_route_support(scope):
    deck = [search(scope=scope), ORACLE, PACT]
    assert "tutor" not in classify_entries(deck, load_tag_config())[1]
    assert analyze(deck).effective == 0


def test_scope_cost_and_destination_change_effective_access():
    def units(tutor):
        return analyze([tutor, ORACLE, PACT]).effective

    full = units(search())
    assert full > units(search(scope="a creature card")) > 0
    assert full > units(search(mv=5)) > 0
    assert full > units(search(destination="on top of it")) > units(search(destination="into your graveyard"))
    assert units(search(scope="an artifact card")) == 0
    assert units(search(scope="a nonland card")) > 0
    assert units(search(quantity=2)) == pytest.approx(2 * full)


def test_coverage_uses_real_library_targets_and_counts_each_tutor_once():
    result = analyze([ORACLE, PACT, search(), search("Scroll", "an instant or sorcery card")])
    assert result.count == 2
    assert set(result.routes[0].covered) == {ORACLE.card.name, PACT.card.name}
    assert 0 < result.routes[0].effective <= result.effective
    assert analyze([ORACLE, PACT, search()]).routes[0].effective == analyze([ORACLE, PACT, search()]).effective
    assert analyze([PACT, search(scope="a creature card")], [ORACLE]).routes[0].effective == 0
    assert analyze([ORACLE, search()]).routes == ()


@pytest.mark.parametrize("scope,dest", [
    ("a creature card with mana value 1 or less", "into your hand"),
    ("a green creature card", "into your hand"),
    ("a Goblin card", "into your hand"),
    ("a creature card with flying", "into your hand"),
    ("a card", "into your graveyard"),
    ("a creature card", "onto the battlefield"),
])
def test_wrong_target_or_zone_does_not_speed_up_hand_combo(scope, dest):
    result = analyze([ORACLE, PACT, search(scope=scope, destination=dest)])
    assert result.routes[0].effective == 0


def test_exact_restrictions_and_costed_activated_abilities():
    tutor = search(scope="a creature card with mana value 2 or less")
    assert analyze([ORACLE, PACT, tutor]).routes[0].covered == (ORACLE.card.name,)
    activated = replace(tutor, card=replace(tutor.card, type_line="Artifact",
                                           oracle_text="{4}, {T}, Sacrifice this artifact: " + tutor.card.oracle_text))
    assert analyze([ORACLE, PACT, activated]).effective < analyze([ORACLE, PACT, tutor]).effective


def test_named_cards_cannot_be_treated_as_unrestricted_and_missing_text_is_safe():
    tutor = search(scope="a card named Example")
    assert analyze([ORACLE, PACT, tutor]).effective == 0
    assert analyze([card("Empty"), search()]).routes == ()


def test_x_search_uses_the_configured_budget_and_checkable_targets():
    tutor = card("Variable", text="Search your library and/or graveyard for a creature card with mana value "
                                  "X or less and put it onto the battlefield. Then shuffle.")
    result = analyze([tutor, ORACLE, PACT, card("Costly", "Creature", 4)])
    assert result.cards[0].targets == (ORACLE.card.name,)
    assert result.effective > 0
    assert result.routes[0].effective == 0
    assert "X = 3" in result.cards[0].reasons[0]


def test_oracle_search_without_comma_and_top_of_library():
    hand = card("Hand", text="Search your library for a card and put it into your hand. Then shuffle.")
    top = card("Top", text="Search your library for an instant or sorcery card, reveal it, then shuffle "
                           "and put that card on top.")
    result = analyze([hand, top, ORACLE, PACT])
    assert result.cards[0].destination == "手牌"
    assert result.cards[1].destination == "牌库顶"
    assert result.routes[0].effective > 1


def test_tutor_list_and_named_targets_keep_internal_commas():
    scoped = search(scope="an artifact, creature, or enchantment card")
    result = analyze([scoped, ORACLE, PACT])
    assert result.effective > 0 and result.cards[0].targets == (ORACLE.card.name,)
    named = search(scope="a card named Pilot, Hero")
    assert analyze([named, card("Pilot, Hero"), card("Pilot")]).cards[0].targets == ("Pilot, Hero",)
    assert analyze([search(scope="a Plains, Island, Swamp, or Mountain card"), ORACLE]).count == 0


def test_opponent_searching_your_library_is_not_your_tutor():
    text = "Target opponent may search your library for a card, put it into your graveyard, then shuffle."
    assert analyze([card("Opponent", text=text), ORACLE]).effective == 0
