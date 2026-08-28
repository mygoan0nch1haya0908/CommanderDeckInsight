from app.analysis.deck_comparator import compare_reports
from app.services import analyze_deck


def test_comparison_is_deterministic_and_exposes_core_metrics(fake_client):
    left = analyze_deck("Krenko, Mob Boss", "1 Sol Ring\n98 Mountain", fake_client)
    right = analyze_deck("Krenko, Mob Boss", "1 Arcane Signet\n98 Mountain", fake_client)
    result = compare_reports(left, right, "快牌", "慢牌")
    assert result.metrics[0] == ("总张数", "100", "100")
    assert any(row[0] == "Power Level" for row in result.metrics)
    assert result == compare_reports(left, right, "快牌", "慢牌")
