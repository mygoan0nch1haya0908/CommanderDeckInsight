from copy import deepcopy

from app.analysis.combat import analyze_combat, load_combat_config
from app.integrations.scryfall_client import card_from_payload
from app.models import CardData, DeckEntry, ResolvedEntry


def entry(name="Attacker", power="4", text="", kind="Creature", mv=3, quantity=1):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, mv, (), kind, text, power=power))


def combat(deck=None, commanders=None):
    return analyze_combat(deck or [], commanders or [], load_combat_config())


def test_scryfall_uses_front_face_for_an_untransformed_attacker():
    card = card_from_payload({"name": "A // B", "cmc": 2, "type_line": "Creature // Creature",
                              "card_faces": [{"power": "2", "type_line": "Creature", "oracle_text": "Flying"},
                                             {"power": "10", "type_line": "Creature", "oracle_text": "Double strike"}],
                              "keywords": ["Flying", "Double strike"]})
    assert card.power == "2"
    result = combat(commanders=[ResolvedEntry(DeckEntry(card.name, 1), card)])
    assert result.commanders[0].damage_per_attack == 2


def test_commander_damage_is_per_commander_and_never_sums_partners():
    result = combat(commanders=[entry("A", "7"), entry("B", "4", "Double strike")])
    assert [(c.damage_per_attack, c.attacks) for c in result.commanders] == [(7, 3), (8, 3)]
    assert result.commanders[0].first_attack == 4
    assert result.commanders[0].earliest_lethal == 6
    assert combat(commanders=[entry(power="7")]).checkpoints[0].damage == 21


def test_haste_evasion_and_double_strike_help_without_inventing_damage():
    def solo(text):
        return combat(commanders=[entry(text=text)])

    plain = solo("")
    assert solo("Haste").commanders[0].first_attack == 3
    assert solo("Double strike").checkpoints[-1].damage == 2 * plain.checkpoints[-1].damage
    assert solo("Flying").checkpoints[-1].damage == plain.checkpoints[-1].damage
    assert solo("Flying").score > plain.score > 0
    assert solo("Target creature gains double strike until end of turn.").score == plain.score


def test_exclude_burn_defender_unknown_power_and_noncreature_tokens():
    deck = [entry("Burn", None, "Deal 10 damage to any target.", "Instant"),
            entry("Wall", "10", "Defender"), entry("Unknown", "*"), entry("Zero", "0"),
            entry("Treasure", None, "Create two Treasure tokens.", "Sorcery"),
            entry("Pacifist", "9", "This creature can't attack.")]
    result = combat(deck)
    assert result.score == 0 and result.skipped
    assert not result.commanders
    assert combat().score == 0


def test_board_and_support_require_real_attackers_and_use_quantities():
    anthem = entry("Anthem", None, "Creatures you control get +1/+1.", "Enchantment", 2, 8)
    tokens = entry("Raise", None, "Create two 1/1 white Soldier creature tokens.", "Instant", 2, 20)
    sword = entry("Sword", None, "Equipped creature gets +3/+0.\nEquip {1}", "Artifact — Equipment", 1, 10)
    assert combat([anthem, sword]).score == 0
    assert combat([tokens, anthem]).score > combat([tokens]).score > 0
    assert combat([sword], [entry()]).score > combat(commanders=[entry()]).score
    assert combat([entry(quantity=24)]).score > combat([entry()]).score


def test_seed_reordering_bounds_and_config_are_deterministic():
    config = load_combat_config()
    other = deepcopy(config)
    other["life"] = 80
    deck = [entry("A", quantity=16), entry("B", "2", "Flying", quantity=10)]
    result = combat(deck)
    assert result == combat(deck[::-1])
    assert 0 < result.score <= 10
    assert analyze_combat(deck, [], other).score < result.score
    assert combat([entry("Big", "100", quantity=99)]).score <= 10


def test_more_ground_damage_does_not_dilute_a_lethal_evasive_commander():
    commander = [entry("Leader", "6", "Flying, double strike")]
    added = combat([entry("Ground", "2", quantity=10)], commander)
    assert added.score == combat(commanders=commander).score == 10
    assert added.checkpoints[0].evasive_pressure == 1


def test_granted_or_listed_abilities_do_not_become_intrinsic():
    grant = "Other creatures you control have flying, haste, double strike."
    clock = combat(commanders=[entry(text=grant)]).commanders[0]
    assert clock.first_attack == 4
    assert clock.damage_per_attack == 4
    assert combat(commanders=[entry(power="0")]).commanders == ()


def test_single_target_extra_combat_and_entering_tokens():
    extra = entry("Charge", None, "Untap all creatures that attacked this turn. After this main phase, "
                  "there is an additional combat phase.", "Sorcery", 2, 8)
    leader = entry("Leader", "3")
    assert combat([extra], [leader]).score > combat(commanders=[leader]).score
    tokens = entry("Maker", "1", "When this creature enters, create two 2/2 green Wolf creature tokens.")
    assert combat(commanders=[tokens]).checkpoints[0].damage == 15


def test_equivalent_renames_do_not_move_other_cards_in_the_sample():
    def with_name(name):
        return combat([entry(name, "3", quantity=18), entry("Mage", "1"), entry("Land", None, kind="Land", quantity=36)])

    assert with_name("A").checkpoints == with_name("Z").checkpoints


def test_single_target_bonus_stays_attached_when_a_better_attacker_arrives():
    from app.analysis.combat import Attacker, Play, _trial

    draws = [Play("Scout", 1, (Attacker(1),)), Play("Aura", 2, (), equipment=2)] + [None] * 10
    leaders = [Play("Leader", 3, (Attacker(2, commander="Leader", strikes=2),))]
    turns = list(_trial(draws, leaders, [2, 3, 4], load_combat_config()))
    # 侦察兵每回合打 3，第四回合指挥官连击额外打 4。
    assert [turn[1] for turn in turns] == [3, 6, 13]
