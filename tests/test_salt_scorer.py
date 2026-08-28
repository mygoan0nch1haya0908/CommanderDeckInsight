from app.analysis.salt_scorer import load_salt_config, score_salt
from app.models import CardClassification, CardTag, TagEvidence


def classified(name, tags, quantity=1):
    return CardClassification(name, quantity, tuple(CardTag(tag, tag, (TagEvidence("reason", "rule", "high"),), "high") for tag in tags))


def test_salt_is_bounded_and_deterministic():
    cards = [classified("Armageddon", ("mass_land_destruction",))]
    assert score_salt(cards, load_salt_config()) == score_salt(cards, load_salt_config())
    assert 0 <= score_salt(cards, load_salt_config()).score <= 100


def test_top_card_and_reasons_are_exposed():
    result = score_salt([classified("Armageddon", ("mass_land_destruction",))], load_salt_config())
    assert result.top_cards[0].card_name == "Armageddon"
    assert result.top_cards[0].reasons
    assert result.tag_contributions["mass_land_destruction"] > 0


def test_high_power_tag_is_not_automatically_high_salt():
    result = score_salt([classified("Efficient Card", ("card_draw", "ramp"))], load_salt_config())
    assert result.score == 0
