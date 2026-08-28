from conftest import make_land_candidates

from app.analysis.land_recommender import apply_recommendations, load_land_categories, load_land_scoring, recommend_lands
from app.models import CardData, DeckEntry, ResolvedEntry


def commander(name="Commander", colors=("R",), text=""):
    return ResolvedEntry(DeckEntry(name, 1), CardData(name, 3, tuple(colors), "Legendary Creature", oracle_text=text))


def spell(name="Spell", quantity=1, cost="{1}{R}", mv=2):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, mv, (), "Instant", mana_cost=cost))


def land(name, quantity, colors=(), type_line="Land", text=""):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, 0, tuple(colors), type_line, oracle_text=text, produced_mana=tuple(colors)))


def plan(deck, commanders, candidates=None, issues=0):
    return recommend_lands(deck, commanders, candidates or make_land_candidates(), load_land_scoring(), load_land_categories(), issues)


def test_mono_color_recommends_only_legal_color_sources():
    result = plan([spell(quantity=60)], [commander(colors=("R",))])
    assert result.success
    assert all(set(item.colors) <= {"R", "C"} for item in result.recommendations)


def test_two_color_distribution_responds_to_pip_demand():
    deck = [spell("Green spell", 50, "{G}{G}", 2), land("Island", 10, ("U",), "Basic Land — Island")]
    result = plan(deck, [commander(colors=("U", "G"))])
    quantities = {item.name: item.quantity for item in result.recommendations}
    assert quantities.get("Forest", 0) > quantities.get("Island", 0)


def test_three_color_deck_prefers_multicolor_land():
    result = plan([spell(quantity=80, cost="{W}{U}{B}", mv=3)], [commander(colors=("W", "U", "B"))])
    assert any(len(item.colors) >= 3 for item in result.recommendations)


def test_five_color_deck_covers_all_commander_colors():
    colors = ("W", "U", "B", "R", "G")
    result = plan([spell(quantity=60, cost="{W}{U}{B}{R}{G}", mv=5)], [commander(colors=colors)])
    produced = {color for item in result.recommendations for color in item.colors}
    assert set(colors) <= produced


def test_colorless_commander_uses_wastes_and_utility():
    result = plan([spell(quantity=70, cost="{3}", mv=3)], [commander(colors=())])
    assert any(item.name == "Wastes" for item in result.recommendations)
    assert all(set(item.colors) <= {"C"} for item in result.recommendations)


def test_partner_commanders_merge_color_identity():
    partners = [commander("A", ("U",), "Partner"), commander("B", ("G",), "Partner")]
    result = plan([spell(quantity=70, cost="{U}{G}")], partners)
    produced = {color for item in result.recommendations for color in item.colors}
    assert {"U", "G"} <= produced


def test_nonbasic_land_is_not_duplicated():
    deck = [spell(quantity=70), land("Command Tower", 1, (), text="Add one mana of any color.")]
    result = plan(deck, [commander(colors=("R",))])
    assert "Command Tower" not in {item.name for item in result.recommendations}


def test_basic_land_addition_is_merged_without_changing_spells():
    recommendations = (next(item for item in plan([spell(quantity=90)], [commander(colors=("R",))]).recommendations if item.name == "Mountain"),)
    updated = apply_recommendations("1 Lightning Bolt\n2 Mountain", recommendations)
    assert "1 Lightning Bolt" in updated
    assert updated.count("Mountain") == 1
    assert f"{2 + recommendations[0].quantity} Mountain" in updated


def test_outside_color_identity_land_is_never_recommended():
    result = plan([spell(quantity=80)], [commander(colors=("R",))])
    assert "Island" not in {item.name for item in result.recommendations}
    assert "Breeding Pool" not in {item.name for item in result.recommendations}


def test_existing_fetch_without_matching_target_is_a_risk():
    fetch = land("Flooded Strand", 1, (), text="Search your library for a Plains or Island land card.")
    result = plan([spell(quantity=70, cost="{3}"), fetch], [commander(colors=())])
    assert any("没有可确认的合法 Fetch 目标" in risk for risk in result.risks)


def test_recommended_fetch_has_enough_targets():
    result = plan([spell(quantity=70, cost="{U}{W}")], [commander(colors=("W", "U"))])
    if result.fetch_count:
        assert result.fetchable_target_count >= result.fetch_count * 2


def test_existing_sources_change_basic_allocation():
    no_sources = plan([spell(quantity=60, cost="{U}{G}")], [commander(colors=("U", "G"))])
    blue_sources = plan([spell(quantity=50, cost="{U}{G}"), land("Island", 10, ("U",), "Basic Land — Island")], [commander(colors=("U", "G"))])
    first = {item.name: item.quantity for item in no_sources.recommendations}
    second = {item.name: item.quantity for item in blue_sources.recommendations}
    assert second.get("Forest", 0) - second.get("Island", 0) > first.get("Forest", 0) - first.get("Island", 0)


def test_utility_lands_do_not_exceed_limit():
    result = plan([spell(quantity=60)], [commander(colors=("R",))])
    assert result.utility_count <= load_land_scoring()["limits"]["max_utility_lands"]


def test_exactly_one_hundred_cards_adds_nothing():
    result = plan([spell(quantity=99)], [commander()])
    assert result.success and result.missing_slots == 0 and not result.recommendations


def test_over_one_hundred_cards_is_rejected():
    result = plan([spell(quantity=100)], [commander()])
    assert not result.success and "超过" in result.error


def test_final_total_is_exactly_one_hundred():
    result = plan([spell(quantity=60)], [commander()])
    assert result.success and result.final_total == 100
    assert sum(item.quantity for item in result.recommendations) == result.missing_slots


def test_empty_commander_is_rejected():
    result = plan([spell(quantity=60)], [])
    assert not result.success and "Commander" in result.error


def test_same_input_produces_same_plan():
    deck = [spell(quantity=70)]
    assert plan(deck, [commander()]) == plan(deck, [commander()])


def test_expensive_land_has_budget_alternative():
    result = plan([spell(quantity=70, cost="{W}{U}")], [commander(colors=("W", "U"))])
    expensive = [item for item in result.recommendations if item.expensive or item.reserved]
    assert expensive
    assert all(item.alternatives for item in expensive)


def test_invalid_partner_pair_is_rejected():
    result = plan([spell(quantity=70)], [commander("A", ("U",)), commander("B", ("G",))])
    assert not result.success and "Partner" in result.error


def test_too_many_parse_issues_is_rejected():
    result = plan([spell(quantity=70)], [commander()], issues=4)
    assert not result.success and "解析问题过多" in result.error
