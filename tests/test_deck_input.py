"""从复制粘贴到报告和配地，全程使用离线卡牌。"""

import pytest

from app.analysis.legality import check_legality
from app.analysis.parser import parse_decklist
from app.analysis.statistics import calculate_statistics
from app.models import CardData, DeckEntry, ResolvedEntry
from app.services import analyze_deck, build_land_preview
from conftest import make_land_candidates

LEADER = "Krenko, Mob Boss"
EXPORT = ("// COMMANDER\n1 Krenko, Mob Boss (M13) 138 *F*\n\nDeck\n"
          "1x Sol Ring (CMM) 396 [Ramp]\n98 Mountain\nSideboard\n1 Counterspell")


@pytest.mark.parametrize("line,expected", [
    ("\ufeff１×　Thassa’s\u200b Oracle (THB) 73 *F*", "Thassa's Oracle"),
    ("1 x [M13:138] Krenko，Mob Boss", LEADER),
    ("1x Sol Ring (CMM) 396 *F* [Ramp] #Mana", "Sol Ring"),
    ("1 Sol Ring [CMM] 396", "Sol Ring"),
    ("1 Delver of Secrets//Insectile Aberration", "Delver of Secrets // Insectile Aberration"),
    ("1 Delver of Secrets / Insectile Aberration", "Delver of Secrets // Insectile Aberration"),
    ("1 Xander's Lounge (SNC) 260", "Xander's Lounge"),
    ("1 Krenko,   Mob Boss", LEADER),
    ("1 B.F.M. (Big Furry Monster) (UGL) 28", "B.F.M. (Big Furry Monster)"),
    ("1 Aetherflux Reservoir # Finisher", "Aetherflux Reservoir"),
])
def test_pasted_names_keep_punctuation_and_drop_print_metadata(line, expected):
    result = parse_decklist(line)
    assert [(e.name, e.quantity) for e in result.entries] == [(expected, 1)]
    assert not result.issues


def test_sections_comments_and_repeated_prints():
    result = parse_decklist("# Artifacts (2)\n1 Sol Ring (CMM) 396\n1x SOL RING (C21) 263\n"
                            "Sideboard (1)\n1 A\nMaybeboard\n1 B\nTokens\n1 C\n"
                            "Deck\n[Lands]\n96 Mountain\nSB: 1 Counterspell\n// a note")
    assert [(e.name, e.quantity, e.lines) for e in result.entries] == [
        ("Sol Ring", 2, (2, 3)), ("Mountain", 96, (12,))]
    assert result.duplicate_names == ["Sol Ring"]
    assert result.issues == []


@pytest.mark.parametrize("bad", ["1x  ", "1  ", "0x Island", "1 [Ramp]", "9" * 4500 + " Island"])
def test_invalid_quantity_or_empty_name_never_reaches_lookup(bad):
    parsed = parse_decklist(bad)
    assert not parsed.entries and parsed.issues[0].line_number == 1


@pytest.mark.parametrize("commanders", ["", LEADER, "1x Krenko, Mob Boss (M13) 138"])
def test_whole_export_counts_one_commander_and_no_sideboard(fake_client, commanders):
    result = analyze_deck(commanders, EXPORT, fake_client)
    assert [c.card.name for c in result["commanders"]] == [LEADER]
    assert result["statistics"]["total_cards"] == 100
    assert result["statistics"]["land_count"] == 98
    assert not result["parse_issues"] and not result["unresolved"]
    assert [e.card.name for e in result["deck"]] == ["Sol Ring", "Mountain"]


def test_plain_names_and_inline_commander(fake_client):
    result = analyze_deck("", "1 Krenko, Mob Boss *CMDR*\n1 Sol Ring\n98 Mountain", fake_client)
    assert [c.card.name for c in result["commanders"]] == [LEADER]
    plain = analyze_deck(LEADER, "Sol Ring\nArcane Signet", fake_client)
    assert len(plain["deck"]) == 2 and not plain["parse_issues"]


def test_conflicting_commanders_are_reported_and_do_not_silently_form_partners(fake_client):
    result = analyze_deck(LEADER, "Commander\n1 Sol Ring\nDeck\n99 Mountain", fake_client)
    assert [c.card.name for c in result["commanders"]] == [LEADER]
    assert result["parse_issues"] and not result["is_complete"]
    _, plan = build_land_preview(LEADER, "Commander\n1 Sol Ring\nDeck\n90 Mountain", fake_client, make_land_candidates())
    assert not plan.success


def test_duplicate_mainboard_commander_does_not_add_a_card_or_allow_auto_land(fake_client):
    text = f"1 {LEADER}\n1 Sol Ring\n98 Mountain"
    result, plan = build_land_preview(LEADER, text, fake_client, make_land_candidates())
    assert result["statistics"]["total_cards"] == 100
    assert any(issue.code == "commander_in_deck" for issue in result["legality_issues"])
    assert not plan.success


def test_aliases_cannot_bypass_singleton_or_split_quantity():
    class AliasClient:
        def get_card(self, name):
            return CardData("Front // Back", 2, (), "Creature // Creature")
    result = analyze_deck("", "1 Front\n1 Back\n1 Front // Back", AliasClient())
    assert [(e.card.name, e.entry.quantity, e.entry.lines) for e in result["deck"]] == [("Front // Back", 3, (1, 2, 3))]
    assert any(issue.code == "singleton" for issue in result["legality_issues"])


def test_snow_basics_and_oracle_copy_exceptions_and_banned_cards():
    def make(name, qty, kind, oracle="", legality="legal"):
        card = CardData(name, 0, (), kind, oracle, legalities={"commander": legality})
        return ResolvedEntry(DeckEntry(name, qty), card)
    cards = [make("Snow-Covered Island", 30, "Basic Snow Land — Island"),
             make("Rats", 20, "Creature", "A deck can have any number of cards named Rats."),
             make("Dwarves", 8, "Creature", "A deck can have up to seven cards named Dwarves."),
             make("Banned", 1, "Artifact", legality="banned")]
    issues = check_legality([make("Stone", 1, "Artifact")], cards, [], [])
    duplicates = [item.message for item in issues if item.code == "singleton"]
    assert len(duplicates) == 1 and "Dwarves" in duplicates[0]
    assert any("Banned" in issue.message for issue in issues)
    assert any("Stone" in issue.message for issue in issues)


def test_spell_front_is_not_a_second_land_or_two_copies_in_stats():
    spell = CardData("Spell // Land", 2, ("U", "R"), "Sorcery // Land", mana_cost="{2/U}{U/R}")
    stats = calculate_statistics([ResolvedEntry(DeckEntry("Spell", 1), spell)], [])
    assert stats["land_count"] == 0 and stats["mana_curve"]["2"] == 1
    assert stats["colored_pips"]["U"] == 2 and stats["colored_pips"]["R"] == 1


def test_land_apply_keeps_sideboard_out_of_the_main_deck(client):
    raw = "Commander\n1 Krenko, Mob Boss\nDeck\n90 Mountain (M13) 243\nSideboard\n2 Mountain\n1 Counterspell"
    body = client.post("/lands/apply", data={"commanders": "", "decklist": raw}).get_data(as_text=True)
    assert "配地方案已应用" in body and ">100<" in body
    assert "2 Mountain\n1 Counterspell" in body and "Counterspell 含有" not in body


def test_unresolved_input_visible_in_compared_deck_and_single_report(client):
    raw = "98 Mountain\n1 Missing Name (TST) 13"
    body = client.post("/", data={"commanders": LEADER, "decklist": raw}).get_data(as_text=True)
    assert "第 2 行" in body and "Missing Name" in body
    compare = client.post("/compare", data={"left_commanders": LEADER, "left_decklist": raw,
                                           "right_commanders": LEADER, "right_decklist": "99 Mountain"})
    assert "未识别" in compare.get_data(as_text=True)


@pytest.mark.parametrize("section", ["Sideboard", "备牌", "Maybeboard", "Tokens", "Companion", "Considering"])
def test_outside_subsections_do_not_change_scores_or_lookup(fake_client, section):
    main = "1 Sol Ring\n98 Mountain"
    baseline = analyze_deck(LEADER, main, fake_client)
    outside = f"\n{section}\n\n// Creatures (1)\n1 Unknown\n[Lands]\n25 Mountain\n1 Counterspell"
    result = analyze_deck(LEADER, main + outside, fake_client)
    assert result["ignored_sections"] and not result["unresolved"]
    for field in ("statistics", "power", "combat", "tutors", "legality_issues"):
        assert result[field] == baseline[field]


def test_outside_prefix_and_restoring_explicit_main():
    result = parse_decklist("1 Sol Ring\nSB: 1 Island\n备牌：1 Mountain\nSideboard\n1 Forest\nMainboard\n98 Mountain")
    assert [(e.name, e.quantity) for e in result.entries] == [("Sol Ring", 1), ("Mountain", 98)]
    assert not result.issues


def test_land_application_with_plain_names_keeps_all_spells(client):
    raw = "Sol Ring\nArcane Signet\nMountain\nSideboard\n1 Island"
    body = client.post("/lands/apply", data={"commanders": LEADER, "decklist": raw}).get_data(as_text=True)
    assert "配地方案已应用" in body and ">100<" in body
    assert "缺少数量" not in body and "Sideboard\n1 Island" in body


def test_empty_invalid_and_full_decks_need_no_candidate_queries(fake_client):
    def unexpected_lookup(*_args):
        pytest.fail("不应在无需补地时请求候选地")
    fake_client.get_cards = unexpected_lookup
    for name, deck in [(LEADER, "Sideboard\n1 Counterspell"), ("Sol Ring", "90 Mountain"),
                       ("", "98 Mountain"), (LEADER, "100 Mountain"), (LEADER, "1 Sol Ring\nMountain")]:
        assert not build_land_preview(name, deck, fake_client)[1].success
    assert build_land_preview(LEADER, "99 Mountain", fake_client)[1].success


def test_only_mutual_partners_and_compatible_background_are_supported():
    from app.analysis.land_recommender import load_land_categories, load_land_scoring, recommend_lands

    def make(name, oracle="", kind="Legendary Creature"):
        return ResolvedEntry(DeckEntry(name, 1), CardData(name, 2, (), kind, oracle))
    for pair, valid in [
        ([make("A", "Partner"), make("B")], False),
        ([make("A", "Partner with C"), make("B", "Partner with A")], False),
        ([make("A", "Partner with B (Reminder.)"), make("B", "Partner with A")], True),
        ([make("A", "Choose a Background"), make("B", kind="Legendary Enchantment — Background")], True),
        ([make("A", "Partner"), make("B", kind="Legendary Enchantment — Background")], False),
    ]:
        issues = check_legality(pair, [], [], [])
        assert any(issue.code == "commander_pair" for issue in issues) != valid
        plan = recommend_lands([make("Spell")], pair, make_land_candidates(), load_land_scoring(), load_land_categories())
        assert plan.success == valid


def test_import_failure_keeps_draft_and_configuration(client):
    response = client.post("/import", data={"deck_url": "https://example.org/invalid", "commanders": LEADER,
                                             "decklist": "98 Mountain", "custom_config": '{"power_weights":{}}'})
    body = response.get_data(as_text=True)
    assert response.status_code == 400 and LEADER in body and "98 Mountain" in body
    assert "&#34;power_weights&#34;" in body


def test_incomplete_second_lookup_keeps_original_deck(app):
    from conftest import FakeClient
    from app.integrations.scryfall_client import ScryfallError

    class Unavailable(FakeClient):
        def get_card(self, name):
            raise ScryfallError("offline")
    clients = iter([FakeClient(), Unavailable()])
    app.config["SCRYFALL_CLIENT_FACTORY"] = lambda: next(clients)
    raw = "1 Sol Ring\n90 Mountain"
    body = app.test_client().post("/lands/apply", data={"commanders": LEADER, "decklist": raw}).get_data(as_text=True)
    assert raw in body and "配地方案已应用" not in body and "保留原牌表" in body


def test_fetch_land_detection_uses_front_type_and_typed_targets():
    from app.analysis.mana_requirements import is_fetch_land

    def fetch(kind, scope):
        card = CardData("Search", 0, (), kind, f"Search your library for a {scope} card.")
        return is_fetch_land(ResolvedEntry(DeckEntry("Search", 1), card))
    assert fetch("Land", "Plains or Island")
    assert not fetch("Sorcery // Land", "basic land")
    assert not fetch("Land", "nonland")


@pytest.mark.parametrize("header", ["// SIDEBOARD //", "# Sideboard ( 2 )", "Sideboard (15 cards)", "备牌区（2 张）", "[SB]"])
def test_decorated_sideboard_headers_keep_everything_after_them_out(header):
    result = parse_decklist(f"99 Mountain\n{header}\n1 Sol Ring\n1 Counterspell")
    assert [(e.name, e.quantity) for e in result.entries] == [("Mountain", 99)]
    assert result.ignored_sections and not result.issues


def test_multiple_inline_categories_and_compact_double_face_names():
    parsed = parse_decklist("1 Pilot [Creature,Commander{top}]\n1 Sol Ring [Ramp{top},Sideboard]\n"
                            "1 Counterspell #Maybeboard\n1 Delver of Secrets/Insectile Aberration\n"
                            "1 Island (M13) 240 ★\n1 Krenko, Mob Boss #Ramp")
    assert [e.name for e in parsed.commanders] == ["Pilot"]
    assert [e.name for e in parsed.entries] == ["Delver of Secrets // Insectile Aberration", "Island", LEADER]
    assert not parsed.issues


def test_export_share_roundtrip_excludes_outside_and_preserves_source(client):
    import re
    from urllib.parse import urlsplit

    body = client.post("/share", data={"commanders": "", "decklist": EXPORT}).get_data(as_text=True)
    path = urlsplit(re.search(r'href="([^"]+/shared/[^"]+)"', body)[1]).path
    shared = client.get(path).get_data(as_text=True)
    assert ">100<" in shared and "已忽略" in shared and "Sideboard\n1 Counterspell" in shared
    assert "Counterspell 含有" not in shared


def test_custom_config_input_extremes_are_reported_without_losing_the_deck(client):
    for bad in ('{"power_weights":{"combat":' + '9' * 4500 + '}}', '[' * 1200 + ']' * 1200):
        body = client.post("/", data={"commanders": LEADER, "decklist": "99 Mountain",
                                      "custom_config": bad}).get_data(as_text=True)
        assert "已回退到默认规则" in body and ">100<" in body


@pytest.mark.parametrize("title", ["Sideboard - 1", "Sideboard:1", "=== 备牌区（1 张） ===", "Sideboard [ 1 ]"])
def test_decorated_count_after_section_title(title):
    parsed = parse_decklist(f"99 Mountain\n{title}\n1 Counterspell")
    assert [e.name for e in parsed.entries] == ["Mountain"] and not parsed.issues


def test_counted_commander_header_does_not_swallow_following_mainboard(fake_client):
    result = analyze_deck("", "Commander (1)\n1 Krenko, Mob Boss\n1 Sol Ring\n98 Mountain", fake_client)
    assert result["statistics"]["total_cards"] == 100 and len(result["commanders"]) == 1
    assert not result["parse_issues"] and not result["legality_issues"]


def test_compare_shows_which_side_has_an_illegal_duplicate(client):
    response = client.post("/compare", data={"left_commanders": LEADER, "left_decklist": "2 Sol Ring\n97 Mountain",
                                              "right_commanders": LEADER, "right_decklist": "99 Mountain"})
    assert "牌组 A · Sol Ring 数量为 2" in response.get_data(as_text=True)
