from app.analysis.bracket_analyzer import analyze_bracket, load_bracket_config
from app.models import CardData, DeckEntry, ResolvedEntry, WinTurnEstimate


def unavailable():
    return WinTurnEstimate(False, None, None, None, "unknown", "low", None, (), (), (), "none")


def entry(name):
    return ResolvedEntry(DeckEntry(name, 1), CardData(name, 1, (), "Artifact"))


def test_highlight_card_is_reported_with_trigger():
    result = analyze_bracket({}, [], unavailable(), [entry("The One Ring")], [], load_bracket_config())
    assert result.bracket >= 3
    assert result.game_changers == ("The One Ring",)
    assert result.triggers


def test_fast_goldfish_route_reaches_highest_project_bracket():
    fast = WinTurnEstimate(True, 2, (3, 4), "win", "high", "high", 9, (), (), (), "goldfish")
    result = analyze_bracket({}, [], fast, [], [], load_bracket_config())
    assert result.bracket == 5


def test_bracket_disclaims_official_status_and_exposes_uncertainty():
    result = analyze_bracket({}, [], unavailable(), [], [], load_bracket_config())
    assert "不是官方" in result.uncertainty[0]
    assert "不代表" in result.disclaimer
