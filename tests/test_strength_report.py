import json

from app.analysis.deck_comparator import compare_reports
from app.analysis.monte_carlo import load_simulation_config, simulate_combo_access
from app.analysis.combo_detector import detect_combos, load_combo_config
from app.integrations.scryfall_client import card_from_payload
from app.models import CardData, DeckEntry, ResolvedEntry
from app.services import analyze_deck


class StrategyClient:
    def get_card(self, name):
        cards = {
            "Pilot": CardData("Pilot", 3, (), "Legendary Creature", power="1"),
            "Striker": CardData("Striker", 3, (), "Legendary Creature", "Flying, double strike", power="6"),
            "Island": CardData("Island", 0, (), "Basic Land — Island"),
            "Thassa's Oracle": CardData("Thassa's Oracle", 2, (), "Creature", power="1"),
            "Demonic Consultation": CardData("Demonic Consultation", 1, (), "Instant"),
            "Relic": CardData("Relic", 2, (), "Artifact"),
            "Approach of the Second Sun": CardData("Approach of the Second Sun", 7, (), "Sorcery"),
        }
        if name in cards:
            return cards[name]
        scope = "an artifact card" if name.startswith("Limited") else "a card"
        return card_from_payload({"name": name, "type_line": "Sorcery", "cmc": 2,
                                  "oracle_text": f"Search your library for {scope}, put it into your hand, then shuffle."})


BASE = "1 Thassa's Oracle\n1 Demonic Consultation\n1 Relic\n93 Island\n"
UNIVERSAL = "1 Search A\n1 Search B\n1 Search C"
LIMITED = UNIVERSAL.replace("Search", "Limited")


def test_only_tutors_matching_the_chosen_route_can_speed_up_goldfish():
    normal = analyze_deck("Pilot", BASE + "3 Island", StrategyClient())
    narrow = analyze_deck("Pilot", BASE + LIMITED, StrategyClient())
    broad = analyze_deck("Pilot", BASE + UNIVERSAL, StrategyClient())
    assert narrow["tutors"].count == broad["tutors"].count == 3
    assert narrow["win_turn"].expected_range == normal["win_turn"].expected_range
    assert narrow["win_turn"].consistency == normal["win_turn"].consistency
    assert 0 < narrow["dimensions"]["tutors"].score < broad["dimensions"]["tutors"].score
    assert broad["win_turn"].expected_range[0] == narrow["win_turn"].expected_range[0] - 1
    assert broad["win_turn"].fastest_turn == normal["win_turn"].fastest_turn
    assert broad["power"].final_score > narrow["power"].final_score
    assert broad["salt"].score == narrow["salt"].score
    assert any(c.key == "tutor" for c in broad["win_turn"].adjustments)


def test_tag_and_weight_overrides_do_not_leak():
    config = {"power_weights": {"combat": 0, "tutors": 0.5}, "tag_overrides": {"Search A": {"remove": ["tutor"]}}}
    changed = analyze_deck("Pilot", BASE + UNIVERSAL, StrategyClient(), custom_config_text=json.dumps(config))
    normal = analyze_deck("Pilot", BASE + UNIVERSAL, StrategyClient())
    assert changed["tutors"].count == 2 and normal["tutors"].count == 3
    assert not any(c.key == "tutor" for c in changed["win_turn"].adjustments)
    assert changed["dimensions"]["combat"].contribution == 0
    assert changed["dimensions"]["tutors"].weight == 0.5
    assert normal["dimensions"]["combat"].contribution > 0
    assert normal["dimensions"]["tutors"].weight == 0.1


def test_pressure_influences_power_and_lower_brackets_without_inventing_a_table_win():
    slow = analyze_deck("Pilot", "99 Island", StrategyClient())
    fast = analyze_deck("Striker", "99 Island", StrategyClient())
    assert fast["combat"].score > slow["combat"].score
    assert fast["power"].final_score > slow["power"].final_score
    assert fast["bracket"].bracket == 3 and slow["bracket"].bracket == 1
    assert not fast["win_turn"].available and not fast["simulation"].available
    assert slow["salt"].score == fast["salt"].score == 0
    labels = [row[0] for row in compare_reports(slow, fast).metrics]
    assert "战斗伤害 / 10" in labels and "折算导师张数" in labels


def test_simulation_combines_routes_as_a_union():
    names = ["Thassa's Oracle", "Demonic Consultation", "Approach of the Second Sun"]
    deck = [ResolvedEntry(DeckEntry(name, 1), StrategyClient().get_card(name)) for name in names]
    combos, _ = detect_combos(deck, [], load_combo_config())
    config = load_simulation_config() | {"opening_hand": 2, "deck_size": 3, "turns": [1], "trials": 128}
    result = simulate_combo_access(deck, [], combos, config)
    assert result.turn_probabilities[1] == 100
    assert all(route[1] < 100 for route in result.route_probabilities.values())


def test_invalid_weights_are_rejected_without_server_error():
    report = analyze_deck("Pilot", "99 Island", StrategyClient(), custom_config_text='{"power_weights":[]}')
    assert report["customization_errors"]
    assert report["dimensions"]["combat"].weight > 0


def test_rendered_report_exposes_both_models_and_comparison(app):
    app.config["SCRYFALL_CLIENT_FACTORY"] = StrategyClient
    client = app.test_client()
    data = {"commanders": "Striker", "decklist": BASE + UNIVERSAL}
    response = client.post("/", data=data)
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "导师强度" in body and "覆盖 2 / 2" in body and "折算 3.00 张" in body
    assert "指挥官伤害" in body and "需命中 2 次" in body and "战斗假设与单卡依据" in body
    assert "单人击倒时间不等于整桌制胜回合" in body
    assert "穿透压力" in body and "权重 12%" in body
    side_by_side = client.post("/compare", data={
        "left_commanders": "Pilot", "left_decklist": BASE + LIMITED,
        "right_commanders": "Striker", "right_decklist": BASE + UNIVERSAL,
    }).get_data(as_text=True)
    assert "折算导师张数" in side_by_side and "对单人累计伤害" in side_by_side
    assert "Pilot 21 次" in side_by_side and "Striker 2 次" in side_by_side


def test_deck_order_does_not_change_simulated_probabilities_or_power():
    cards = (BASE + UNIVERSAL).splitlines()
    first = analyze_deck("Pilot", "\n".join(cards), StrategyClient())
    second = analyze_deck("Pilot", "\n".join(reversed(cards)), StrategyClient())
    for field in ("tutors", "combat", "simulation", "power"):
        assert first[field] == second[field]
