from app.analysis.statistics import calculate_statistics
from app.models import CardData, DeckEntry, ResolvedEntry


def item(name, quantity, mv, colors, type_line, cost=""):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, mv, tuple(colors), type_line, mana_cost=cost))


def test_calculates_core_statistics():
    commander = item("Krenko", 1, 4, ("R",), "Legendary Creature", "{2}{R}{R}")
    deck = [item("Mountain", 37, 0, ("R",), "Basic Land — Mountain"), item("Spell", 2, 2, ("R",), "Sorcery", "{1}{R}")]
    stats = calculate_statistics(deck, [commander])
    assert stats["total_cards"] == 40
    assert stats["land_count"] == 37
    assert stats["average_mana_value"] == 2.67
    assert stats["mana_curve"]["2"] == 2
    assert stats["colored_pips"]["R"] == 4
    assert stats["type_distribution"]["Sorcery"] == 2
