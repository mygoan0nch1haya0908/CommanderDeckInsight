from app.analysis.land_recommender import load_land_scoring
from app.analysis.mana_requirements import analyze_existing_sources, calculate_weighted_demand
from app.models import CardData, DeckEntry, ResolvedEntry


def spell(name, cost, mv, quantity=1):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, mv, (), "Instant", mana_cost=cost))


def land(name, colors, type_line="Land", quantity=1, text=""):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, 0, tuple(colors), type_line, oracle_text=text, produced_mana=tuple(colors)))


def test_counts_repeated_colored_pips():
    demand = calculate_weighted_demand([spell("Cryptic", "{1}{U}{U}{U}", 4)], load_land_scoring())
    assert demand["U"] == 3


def test_hybrid_and_phyrexian_symbols_are_counted():
    demand = calculate_weighted_demand([spell("Hybrid", "{W/U}{U/P}", 2)], load_land_scoring())
    assert demand["W"] > 0
    assert demand["U"] > demand["W"]


def test_low_cost_high_pip_spell_gets_more_weight():
    demand = calculate_weighted_demand([spell("Early", "{U}{U}", 1), spell("Late", "{6}{R}", 7)], load_land_scoring())
    assert demand["U"] / 2 > demand["R"]


def test_double_faced_combined_mana_cost_is_counted():
    demand = calculate_weighted_demand([spell("Front // Back", "{U} // {2}{R}", 3)], load_land_scoring())
    assert demand["U"] > 0 and demand["R"] > 0


def test_existing_sources_include_multicolor_and_any_color():
    lands = [land("Dual", ("U", "G")), land("Tower", (), text="Add one mana of any color.")]
    sources = analyze_existing_sources(lands, {"U", "G"})
    assert sources["U"] == 2 and sources["G"] == 2
