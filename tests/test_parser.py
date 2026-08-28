from app.analysis.parser import parse_commanders, parse_decklist


def test_parses_supported_formats_and_ignores_sections():
    result = parse_decklist("Lands:\n10 Forest\n\nArtifacts\n1x Sol Ring")
    assert [(entry.name, entry.quantity) for entry in result.entries] == [("Forest", 10), ("Sol Ring", 1)]
    assert not result.issues


def test_merges_duplicate_input_and_reports_it():
    result = parse_decklist("1 Sol Ring\n2 sol ring")
    assert result.entries[0].quantity == 3
    assert result.duplicate_names == ["Sol Ring"]


def test_reports_bad_quantity_and_unrecognized_line():
    result = parse_decklist("0 Forest\nSol Ring")
    assert len(result.issues) == 2
    assert "数量" in result.issues[0].message


def test_commanders_are_separate_and_limited():
    result = parse_commanders("A\nB\nC")
    assert len(result.entries) == 2
    assert "最多" in result.issues[0].message


def test_commander_rejects_quantity():
    result = parse_commanders("1 Krenko, Mob Boss")
    assert not result.entries
    assert result.issues
