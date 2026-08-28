from app.analysis.mana_base_validator import validate_land_plan
from app.models import CardData, DeckEntry, LandRecommendation, ResolvedEntry


def resolved(name, quantity=1, colors=(), type_line="Land"):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, 0, tuple(colors), type_line))


def recommendation(name, quantity=1, colors=()):
    return LandRecommendation(name, quantity, "reason", tuple(colors), (), False, None, False, False, ())


def test_validator_rejects_nonbasic_duplicates_and_wrong_total():
    deck = [resolved("Spell", 97, type_line="Instant"), resolved("Command Tower")]
    valid, errors = validate_land_plan(deck, [resolved("Commander", colors=("R",), type_line="Legendary Creature")], [recommendation("Command Tower")])
    assert not valid
    assert any("已存在" in error for error in errors)


def test_validator_allows_repeated_basic_lands():
    deck = [resolved("Spell", 89, type_line="Instant")]
    valid, errors = validate_land_plan(deck, [resolved("Commander", colors=("R",), type_line="Legendary Creature")], [recommendation("Mountain", 10, ("R",))])
    assert valid and not errors


def test_validator_rejects_color_outside_identity():
    deck = [resolved("Spell", 98, type_line="Instant")]
    valid, errors = validate_land_plan(deck, [resolved("Commander", colors=("R",), type_line="Legendary Creature")], [recommendation("Island", 1, ("U",))])
    assert not valid and any("颜色标识" in error for error in errors)
