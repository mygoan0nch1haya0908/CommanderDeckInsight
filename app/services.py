from typing import Any

from app.analysis.land_recommender import candidate_names, land_plan_error, load_land_categories, load_land_scoring, recommend_lands
from app.analysis.legality import check_legality
from app.analysis.parser import parse_commanders, parse_decklist
from app.analysis.report_builder import build_report
from app.integrations.scryfall_client import CardNotFoundError, ScryfallClient, ScryfallError
from app.models import CardData, DeckEntry, ParseIssue, ResolvedEntry


def _lookup(entries: list[DeckEntry], client: ScryfallClient) -> tuple[dict[str, CardData], list[str], list[str]]:
    names = {entry.name.casefold(): entry.name for entry in entries}
    bulk = getattr(client, "resolve_cards", None)
    if callable(bulk) and names:
        try:
            cards, missing = bulk(list(names.values()))
            return cards, missing, []
        except ScryfallError as exc:
            return exc.resolved, exc.not_found, [str(exc)]

    cards, missing, errors = {}, [], []
    for key, name in names.items():
        try:
            cards[key] = client.get_card(name)
        except CardNotFoundError:
            missing.append(name)
        except ScryfallError as exc:
            errors.append(f"{name} 查询失败。{exc}")
    return cards, missing, errors


def _canonical_entries(entries: list[DeckEntry], cards: dict[str, CardData]) -> list[ResolvedEntry]:
    """按返回的规范卡名再次合并，保留每个原始行号。"""
    unique: dict[str, ResolvedEntry] = {}
    for entry in entries:
        card = cards.get(entry.name.casefold())
        if not card:
            continue
        key = card.name.casefold()
        existing = unique.get(key)
        quantity, lines = entry.quantity, entry.lines
        if existing:
            quantity += existing.entry.quantity
            lines = tuple(sorted(lines + existing.entry.lines))
        unique[key] = ResolvedEntry(DeckEntry(card.name, quantity, lines), card)
    return list(unique.values())


def analyze_deck(
    commander_text: str,
    deck_text: str,
    client: ScryfallClient,
    tag_config: dict[str, Any] | None = None,
    combo_config: dict[str, Any] | None = None,
    win_turn_config: dict[str, Any] | None = None,
    power_config: dict[str, Any] | None = None,
    custom_config_text: str = "",
    *,
    tutor_config: dict[str, Any] | None = None,
    combat_config: dict[str, Any] | None = None,
) -> dict[str, object]:
    commander_parse = parse_commanders(commander_text, allow_export=True)
    deck_parse = parse_decklist(deck_text)
    explicit = commander_parse.entries
    embedded = deck_parse.commanders
    command_entries = explicit or embedded
    cards, unresolved, service_errors = _lookup(explicit + embedded + deck_parse.entries, client)
    commanders = _canonical_entries(command_entries, cards)
    deck = _canonical_entries(deck_parse.entries, cards)
    command_names = {item.card.name.casefold() for item in commanders}
    if explicit and embedded:
        marked = {item.card.name.casefold() for item in _canonical_entries(embedded, cards)}
        if marked != command_names:
            commander_parse.issues.append(ParseIssue(embedded[0].lines[0], embedded[0].name,
                                                     "牌表标记与指挥官输入框不一致，暂按输入框分析，请核对。"))
    for item in commanders:
        if item.entry.quantity > 1:
            commander_parse.issues.append(ParseIssue(item.entry.lines[-1], item.card.name, "同一指挥官以多个名字重复录入。"))
    commanders = [ResolvedEntry(DeckEntry(i.card.name, 1, i.entry.lines), i.card) for i in commanders]
    duplicates = [i.card.name for i in deck if len(i.entry.lines) > 1]
    issues = check_legality(commanders, deck, unresolved, duplicates)
    # 先保留重复警告，再排除主牌中的指挥官，避免统计与评分计入两次。
    deck = [i for i in deck if i.card.name.casefold() not in command_names]
    unknown = {name.casefold() for name in unresolved}
    unresolved_lines = [
        f"{source}第 {number} 行 · {entry.name}"
        for source, entries in (("指挥官框", explicit), ("牌表", embedded + deck_parse.entries))
        for entry in entries if entry.name.casefold() in unknown for number in entry.lines
    ]
    report = build_report(
        deck, commanders, tag_config=tag_config, combo_config=combo_config,
        win_turn_config=win_turn_config, power_config=power_config, custom_config_text=custom_config_text,
        tutor_config=tutor_config, combat_config=combat_config,
    )
    return {
        **report,
        "legality_issues": issues,
        "parse_issues": commander_parse.issues + deck_parse.issues,
        "unresolved": unresolved, "service_errors": service_errors,
        "unresolved_lines": unresolved_lines, "ignored_sections": deck_parse.ignored_sections,
        "is_complete": bool(commanders and deck) and not unresolved and not service_errors and not commander_parse.issues and not deck_parse.issues,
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
    if not deck:
        return report, land_plan_error(deck, commanders, "未识别到主牌，请先录入主牌。")
    if report["parse_issues"]:
        return report, land_plan_error(deck, commanders, "请先修正录入格式或分区冲突，避免按缺失牌张补地。")
    for issue in report["legality_issues"]:
        if issue.code in {"missing_commander", "commander_in_deck", "commander_pair", "commander_type", "format_legality"}:
            return report, land_plan_error(deck, commanders, issue.message)
    categories = load_land_categories()
    try:
        if report["statistics"]["total_cards"] >= 100:
            candidate_cards = []
        else:
            candidate_cards = candidates if candidates is not None else client.get_cards(candidate_names(categories))
    except (CardNotFoundError, ScryfallError):
        return report, land_plan_error(deck, commanders, "候选地数据获取失败，未生成部分配地方案。")
    plan = recommend_lands(
        deck, commanders, candidate_cards, load_land_scoring(), categories,
        parse_issue_count=len(report["parse_issues"]),
    )
    return report, plan
