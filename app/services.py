from collections.abc import Iterable
from typing import Any

from app.analysis.classifier import classify_entries, load_tag_config
from app.analysis.combo_detector import detect_combos, load_combo_config
from app.analysis.win_turn_estimator import estimate_win_turn, load_win_turn_config
from app.analysis.land_recommender import candidate_names, land_plan_error, load_land_categories, load_land_scoring, recommend_lands
from app.analysis.power_scorer import load_power_config, score_power
from app.analysis.salt_scorer import load_salt_config, score_salt
from app.analysis.bracket_analyzer import analyze_bracket, load_bracket_config
from app.analysis.monte_carlo import load_simulation_config, simulate_combo_access
from app.analysis.customization import CustomizationError, apply_customization
from app.analysis.legality import check_legality
from app.analysis.parser import parse_commanders, parse_decklist
from app.analysis.statistics import calculate_statistics
from app.integrations.scryfall_client import CardNotFoundError, ScryfallClient, ScryfallError
from app.models import DeckEntry, ResolvedEntry


def analyze_deck(
    commander_text: str,
    deck_text: str,
    client: ScryfallClient,
    tag_config: dict[str, Any] | None = None,
    combo_config: dict[str, Any] | None = None,
    win_turn_config: dict[str, Any] | None = None,
    power_config: dict[str, Any] | None = None,
    custom_config_text: str = "",
) -> dict[str, object]:
    commander_parse = parse_commanders(commander_text)
    deck_parse = parse_decklist(deck_text)
    unresolved: list[str] = []
    service_errors: list[str] = []

    def resolve(entries: Iterable[DeckEntry]) -> list[ResolvedEntry]:
        result: list[ResolvedEntry] = []
        for entry in entries:
            try:
                result.append(ResolvedEntry(entry, client.get_card(entry.name)))
            except CardNotFoundError:
                unresolved.append(entry.name)
            except ScryfallError as exc:
                service_errors.append(f"{entry.name}：{exc}")
        return result

    bulk_resolver = getattr(client, "resolve_cards", None)
    if callable(bulk_resolver):
        all_entries = commander_parse.entries + deck_parse.entries
        unique_names = list(dict.fromkeys(entry.name for entry in all_entries))
        try:
            cards_by_name, missing_names = bulk_resolver(unique_names)
            unresolved.extend(missing_names)
            commanders = [ResolvedEntry(entry, cards_by_name[entry.name.casefold()])
                          for entry in commander_parse.entries if entry.name.casefold() in cards_by_name]
            deck = [ResolvedEntry(entry, cards_by_name[entry.name.casefold()])
                    for entry in deck_parse.entries if entry.name.casefold() in cards_by_name]
        except ScryfallError as exc:
            service_errors.append(str(exc))
            commanders, deck = [], []
    else:
        commanders = resolve(commander_parse.entries)
        deck = resolve(deck_parse.entries)
    issues = check_legality(commanders, deck, unresolved, deck_parse.duplicate_names)
    active_tag_config = tag_config or load_tag_config()
    active_power_config = power_config or load_power_config()
    customization_notes: tuple[str, ...] = ()
    customization_errors: tuple[str, ...] = ()
    try:
        active_tag_config, active_power_config, customization_notes = apply_customization(
            active_tag_config, active_power_config, custom_config_text
        )
    except CustomizationError as exc:
        customization_errors = (str(exc),)
    classifications, tag_counts = classify_entries(commanders + deck, active_tag_config)
    tag_summary = [
        {"key": key, "label": active_tag_config["tags"][key]["label"], "count": count}
        for key, count in tag_counts.items()
    ]
    statistics = calculate_statistics(deck, commanders)
    complete_combos, near_combos = detect_combos(deck, commanders, combo_config or load_combo_config())
    win_turn = estimate_win_turn(
        complete_combos, tag_counts, statistics, deck, commanders,
        win_turn_config or load_win_turn_config(),
    )
    power = score_power(tag_counts, complete_combos, win_turn, statistics, deck, commanders, active_power_config)
    salt = score_salt(classifications, load_salt_config())
    bracket = analyze_bracket(tag_counts, complete_combos, win_turn, deck, commanders, load_bracket_config())
    simulation = simulate_combo_access(deck, commanders, complete_combos, load_simulation_config())
    return {
        "commanders": commanders, "deck": deck,
        "statistics": statistics, "legality_issues": issues,
        "classifications": classifications, "tag_summary": tag_summary,
        "complete_combos": complete_combos, "near_combos": near_combos,
        "win_turn": win_turn,
        "power": power, "salt": salt, "bracket": bracket,
        "simulation": simulation,
        "customization_notes": customization_notes, "customization_errors": customization_errors,
        "parse_issues": commander_parse.issues + deck_parse.issues,
        "unresolved": unresolved, "service_errors": service_errors,
        "is_complete": not unresolved and not service_errors and not commander_parse.issues and not deck_parse.issues,
    }


def build_land_preview(
    commander_text: str,
    deck_text: str,
    client: ScryfallClient,
    candidates=None,
    custom_config_text: str = "",
) -> tuple[dict[str, object], object]:
    """只有显式预览/应用操作才调用，不参与普通分析。"""
    report = analyze_deck(commander_text, deck_text, client, custom_config_text=custom_config_text)
    deck = report["deck"]
    commanders = report["commanders"]
    if report["service_errors"]:
        return report, land_plan_error(deck, commanders, "Scryfall 数据服务不可用，未生成部分配地方案。")
    if report["unresolved"]:
        return report, land_plan_error(deck, commanders, "存在无法识别的卡牌，无法保证配地结果。")
    categories = load_land_categories()
    try:
        candidate_cards = candidates if candidates is not None else client.get_cards(candidate_names(categories))
    except (CardNotFoundError, ScryfallError):
        return report, land_plan_error(deck, commanders, "候选地数据获取失败，未生成部分配地方案。")
    plan = recommend_lands(
        deck, commanders, candidate_cards, load_land_scoring(), categories,
        parse_issue_count=len(report["parse_issues"]),
    )
    return report, plan
