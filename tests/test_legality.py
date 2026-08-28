from app.analysis.legality import check_legality
from app.models import CardData, DeckEntry, ResolvedEntry


def resolved(name, quantity=1, colors=(), type_line="Artifact"):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, 1, tuple(colors), type_line))


def test_checks_color_singleton_and_deck_size():
    issues = check_legality([resolved("Krenko", colors=("R",))], [resolved("Counterspell", 2, ("U",), "Instant")], [], [])
    assert {issue.code for issue in issues} >= {"color_identity", "singleton", "deck_size"}


def test_basic_lands_may_repeat():
    deck = [resolved("Mountain", 99, ("R",), "Basic Land — Mountain")]
    issues = check_legality([resolved("Krenko", colors=("R",))], deck, [], [])
    assert not [issue for issue in issues if issue.code == "singleton"]


def test_commander_in_main_deck_is_reported():
    commander = resolved("Krenko", colors=("R",))
    issues = check_legality([commander], [resolved("Krenko", colors=("R",))], [], [])
    assert "commander_in_deck" in {issue.code for issue in issues}
