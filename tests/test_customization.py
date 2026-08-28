import pytest

from app.analysis.classifier import load_tag_config
from app.analysis.customization import CustomizationError, apply_customization
from app.analysis.power_scorer import load_power_config
from app.services import analyze_deck


def test_customization_applies_to_one_analysis_only(fake_client):
    custom = '{"tag_overrides":{"Mountain":{"add":["card_draw"],"remove":[]}}}'
    report = analyze_deck("Krenko, Mob Boss", "98 Mountain\n1 Sol Ring", fake_client, custom_config_text=custom)
    normal = analyze_deck("Krenko, Mob Boss", "98 Mountain\n1 Sol Ring", fake_client)
    assert next(item["count"] for item in report["tag_summary"] if item["key"] == "card_draw") == 98
    assert all(item["key"] != "card_draw" for item in normal["tag_summary"])
    assert report["customization_notes"]


def test_power_weight_override_does_not_mutate_base_config():
    tags, power = load_tag_config(), load_power_config()
    original = power["dimensions"]["fast_mana"]["weight"]
    _, changed, _ = apply_customization(tags, power, '{"power_weights":{"fast_mana":0.5}}')
    assert changed["dimensions"]["fast_mana"]["weight"] == 0.5
    assert power["dimensions"]["fast_mana"]["weight"] == original


@pytest.mark.parametrize("raw", [
    "not-json",
    '{"power_weights":{"unknown":0.2}}',
    '{"power_weights":{"fast_mana":2}}',
    '{"tag_overrides":{"Sol Ring":{"add":["unknown"]}}}',
])
def test_rejects_invalid_customization(raw):
    with pytest.raises(CustomizationError):
        apply_customization(load_tag_config(), load_power_config(), raw)
