import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from app.analysis.legality import partner_pair_supported
from app.analysis.mana_base_validator import BASIC_LANDS, validate_land_plan
from app.analysis.mana_requirements import analyze_existing_sources, calculate_weighted_demand, fetch_land_types, is_fetch_land, is_tapped_land, land_produced_colors
from app.analysis.parser import BULLET, ENTRY_PATTERN, parse_decklist
from app.card_names import clean_text
from app.models import CardData, DeckEntry, LandPlan, LandRecommendation, ResolvedEntry

DEFAULT_SCORING_PATH = Path(__file__).parents[1] / "config" / "land_scoring.json"
DEFAULT_CATEGORIES_PATH = Path(__file__).parents[1] / "config" / "land_categories.json"
BASIC_BY_COLOR = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest", "C": "Wastes"}


def load_land_scoring(path: str | Path = DEFAULT_SCORING_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_land_categories(path: str | Path = DEFAULT_CATEGORIES_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def candidate_names(categories: dict[str, Any]) -> list[str]:
    return [item["name"] for item in categories["lands"]]


def _metadata(categories: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["name"].casefold(): item for item in categories["lands"]}


def _supports(card: CardData, meta: dict[str, Any], commander_colors: set[str]) -> set[str]:
    item = ResolvedEntry(DeckEntry(card.name, 1), card)
    return (land_produced_colors(item, commander_colors) | set(meta.get("supports", []))) & (commander_colors | {"C"})


def recommend_lands(
    deck: list[ResolvedEntry],
    commanders: list[ResolvedEntry],
    candidates: list[CardData],
    scoring: dict[str, Any],
    categories: dict[str, Any],
    parse_issue_count: int = 0,
) -> LandPlan:
    """生成配地预览；本函数不修改用户牌表。"""
    commander_count = len(commanders)
    current_valid = sum(item.entry.quantity for item in deck)
    current_lands = sum(item.entry.quantity for item in deck if "Land" in item.card.front_type)
    empty_sources = {color: 0 for color in ("W", "U", "B", "R", "G", "C")}

    def failure(message: str, missing: int = 0) -> LandPlan:
        return LandPlan(False, message, current_valid, commander_count, missing, current_lands, 0,
                        current_valid + commander_count, {}, empty_sources, empty_sources, (), 0, 0, 0, 0, 0, 0, ())

    if not commanders:
        return failure("没有可识别的 Commander，无法自动配地。")
    if any(item.card.legalities and item.card.legalities.get("commander") != "legal" for item in commanders):
        return failure("Commander 的 Scryfall 合法性无法确认。")
    if commander_count > 2 or not partner_pair_supported(commanders):
        return failure("当前双 Commander 组合无法确认符合 Partner/Background 结构。")
    commander_names = {item.card.name.casefold() for item in commanders}
    if any(item.card.name.casefold() in commander_names for item in deck):
        return failure("Commander 同时出现在主牌表中，请先移除重复项。")
    if parse_issue_count > scoring["limits"]["max_parse_issues"]:
        return failure("牌表解析问题过多，无法可靠自动配地。")

    missing = 100 - commander_count - current_valid
    if missing < 0:
        return failure("当前有效牌张已超过 100，请先删除牌张。", missing)

    colors = {color for item in commanders for color in item.card.color_identity}
    demand = calculate_weighted_demand(deck, scoring)
    before = analyze_existing_sources(deck, colors)
    risks: list[str] = []
    if parse_issue_count:
        risks.append("牌表包含无法解析的行；确认应用即表示接受此预览可能不完整。")
    if missing == 0:
        return LandPlan(True, None, current_valid, commander_count, 0, current_lands, 0, 100, demand, before, before, (), 0, 0, 0, 0, 0, 0, tuple(risks))

    meta_by_name = _metadata(categories)
    existing_nonbasics = {item.card.name.casefold() for item in deck if "Land" in item.card.front_type and item.card.name not in BASIC_LANDS}
    legal: list[tuple[CardData, dict[str, Any], set[str]]] = []
    for card in candidates:
        meta = meta_by_name.get(card.name.casefold())
        if not meta or "Land" not in card.front_type or card.name.casefold() in existing_nonbasics:
            continue
        if card.legalities.get("commander", "legal") != "legal" or set(card.color_identity) - colors:
            continue
        if "tribal" in meta.get("categories", []) and not _has_tribal_support(deck, scoring):
            continue
        supports = _supports(card, meta, colors)
        if not colors and supports - {"C"}:
            continue
        if len(colors) == 1 and len(supports & colors) > 1:
            continue
        legal.append((card, meta, supports))

    basic_names = {BASIC_BY_COLOR[color] for color in (colors or {"C"})}
    basics_available = {card.name for card, _, _ in legal if card.name in basic_names}
    if basics_available != basic_names:
        return failure("Scryfall 候选池缺少合法基本地，无法保证精确补足。", missing)

    existing_basics = sum(item.entry.quantity for item in deck if item.card.name in BASIC_LANDS)
    final_land_count = current_lands + missing
    desired_basic_total = math.ceil(final_land_count * scoring["limits"]["minimum_basic_fraction"])
    basic_slots = min(missing, max(0, desired_basic_total - existing_basics))
    nonbasic_slots = missing - basic_slots
    selected: list[tuple[CardData, dict[str, Any], set[str]]] = []
    source_state = Counter(before)

    def score(item: tuple[CardData, dict[str, Any], set[str]]) -> tuple[float, str]:
        card, meta, supports = item
        value = float(scoring["scores"]["base"])
        for color in supports:
            target = demand.get(color, 0.0)
            value += max(0.0, target - source_state[color]) * scoring["scores"]["color_gap"]
        value += len(supports) * scoring["scores"]["color_count"]
        cats = set(meta.get("categories", []))
        if "typed" in cats:
            value += scoring["scores"]["typed"]
        if "fetch" in cats:
            value += scoring["scores"]["fetch"]
        if "utility" in cats:
            value += scoring["scores"]["utility"]
        if is_tapped_land(ResolvedEntry(DeckEntry(card.name, 1), card)):
            value += scoring["scores"]["tapped"]
        return value, card.name

    nonbasics = [item for item in legal if item[0].name not in BASIC_LANDS]
    while len(selected) < nonbasic_slots:
        utility_count = sum("utility" in item[1].get("categories", []) for item in selected)
        tapped_count = sum(is_tapped_land(ResolvedEntry(DeckEntry(item[0].name, 1), item[0])) for item in selected)
        fetch_count = sum("fetch" in item[1].get("categories", []) for item in selected)
        target_type_counts: Counter[str] = Counter()
        for existing in deck:
            for land_type in ("Plains", "Island", "Swamp", "Mountain", "Forest"):
                if land_type in existing.card.front_type:
                    target_type_counts[land_type] += existing.entry.quantity
        for selected_card, _, _ in selected:
            for land_type in ("Plains", "Island", "Swamp", "Mountain", "Forest"):
                if land_type in selected_card.front_type:
                    target_type_counts[land_type] += 1
        for color in colors:
            basic_name = BASIC_BY_COLOR[color]
            if basic_name != "Wastes":
                target_type_counts[basic_name] += basic_slots
        eligible = []
        for item in nonbasics:
            card, meta, supports = item
            cats = set(meta.get("categories", []))
            if item in selected or ("utility" in cats and utility_count >= scoring["limits"]["max_utility_lands"]):
                continue
            if "fetch" in cats:
                fetch_types = fetch_land_types(ResolvedEntry(DeckEntry(card.name, 1), card))
                matching_targets = sum(target_type_counts[land_type] for land_type in fetch_types)
                if not fetch_types or matching_targets < (fetch_count + 1) * scoring["limits"]["fetch_targets_per_fetch"]:
                    continue
            if is_tapped_land(ResolvedEntry(DeckEntry(card.name, 1), card)) and tapped_count >= math.floor(final_land_count * scoring["limits"]["max_tapped_ratio"]):
                continue
            if not supports and "utility" not in cats and "fetch" not in cats:
                continue
            eligible.append(item)
        if not eligible:
            basic_slots += nonbasic_slots - len(selected)
            nonbasic_slots = len(selected)
            break
        chosen = sorted(eligible, key=lambda item: (-score(item)[0], score(item)[1]))[0]
        selected.append(chosen)
        for color in chosen[2]:
            source_state[color] += 1

    basic_counts: Counter[str] = Counter()
    basic_colors = sorted(colors or {"C"})
    for _ in range(basic_slots):
        chosen_color = sorted(basic_colors, key=lambda color: (-(demand.get(color, 0.0) + 1) / (source_state[color] + 1), color))[0]
        basic_counts[BASIC_BY_COLOR[chosen_color]] += 1
        source_state[chosen_color] += 1

    recommendations: list[LandRecommendation] = []
    expensive_threshold = float(scoring["limits"]["expensive_usd"])
    for card, meta, supports in selected:
        price = card.prices.get("usd")
        expensive = bool(price and _safe_float(price) >= expensive_threshold)
        cats = tuple(meta.get("categories", []))
        reason = meta.get("reason") or f"补足 {', '.join(sorted(supports)) or '功能性'} 法术力来源。"
        recommendations.append(LandRecommendation(card.name, 1, reason, tuple(sorted(supports)), cats,
                                                   is_tapped_land(ResolvedEntry(DeckEntry(card.name, 1), card)),
                                                   price, expensive, card.reserved, tuple(meta.get("alternatives", []))))
    for name in sorted(basic_counts):
        color = next(color for color, basic in BASIC_BY_COLOR.items() if basic == name)
        recommendations.append(LandRecommendation(name, basic_counts[name], f"精确补足 {color} 色来源缺口并保留基本地比例。",
                                                   (color,), ("basic",), False, None, False, False, ()))

    valid, validation_errors = validate_land_plan(deck, commanders, recommendations)
    if not valid:
        return failure("；".join(validation_errors), missing)
    after = dict(before)
    for item in recommendations:
        for color in item.colors:
            after[color] = after.get(color, 0) + item.quantity
    existing_fetch_items = [item for item in deck if is_fetch_land(item)]
    fetch_count = sum("fetch" in item.categories for item in recommendations)
    final_type_counts: Counter[str] = Counter()
    for item in deck:
        for land_type in ("Plains", "Island", "Swamp", "Mountain", "Forest"):
            if land_type in item.card.front_type:
                final_type_counts[land_type] += item.entry.quantity
    for card, meta, _ in selected:
        for land_type in ("Plains", "Island", "Swamp", "Mountain", "Forest"):
            if land_type in card.front_type:
                final_type_counts[land_type] += 1
    for name, quantity in basic_counts.items():
        if name != "Wastes":
            final_type_counts[name] += quantity
    fetchable_targets = sum(final_type_counts.values())
    for fetch_item in existing_fetch_items:
        wanted = fetch_land_types(fetch_item)
        if wanted and not sum(final_type_counts[item] for item in wanted):
            risks.append(f"现有 {fetch_item.card.name} 没有可确认的合法 Fetch 目标。")
    if any(item.expensive or item.reserved for item in recommendations):
        risks.append("方案包含高价或 Reserved List 地牌，请查看预算替代建议。")
    return LandPlan(
        True, None, current_valid, commander_count, missing, current_lands, missing, 100, demand, before, after,
        tuple(recommendations), sum(item.quantity for item in recommendations if item.enters_tapped),
        sum(item.quantity for item in recommendations if "basic" in item.categories),
        sum(item.quantity for item in recommendations if "basic" not in item.categories),
        sum(item.quantity for item in recommendations if "utility" in item.categories), fetch_count,
        fetchable_targets, tuple(risks),
    )


def land_plan_error(deck: list[ResolvedEntry], commanders: list[ResolvedEntry], message: str) -> LandPlan:
    current_valid = sum(item.entry.quantity for item in deck)
    current_lands = sum(item.entry.quantity for item in deck if "Land" in item.card.front_type)
    empty = {color: 0 for color in ("W", "U", "B", "R", "G", "C")}
    return LandPlan(False, message, current_valid, len(commanders), 0, current_lands, 0,
                    current_valid + len(commanders), {}, empty, empty, (), 0, 0, 0, 0, 0, 0, ())


def apply_recommendations(deck_text: str, recommendations: tuple[LandRecommendation, ...]) -> str:
    """只更新已解析的主牌行，新增地牌放在主牌末尾，保留其他分区。"""
    if not recommendations:
        return deck_text
    entries = parse_decklist(deck_text).entries
    if not entries:
        return deck_text
    lines = deck_text.splitlines()
    last = max(entry.lines[-1] for entry in entries)
    additions = {item.name.casefold(): item for item in recommendations}
    for entry in entries:
        key = entry.name.casefold()
        for number in entry.lines:
            raw = lines[number - 1]
            # 纯卡名清单加入带数量的地后，原主牌也需明确数量。
            line = BULLET.sub("", clean_text(raw))
            if not ENTRY_PATTERN.fullmatch(line):
                lines[number - 1] = f"1 {line}"
        if key in additions and additions[key].name in BASIC_LANDS:
            item = additions.pop(key)
            # 只增加第一行的数量，避免抹掉其他印次、标签或注释。
            first = entry.lines[0] - 1
            line = BULLET.sub("", clean_text(lines[first]))
            match = ENTRY_PATTERN.fullmatch(line)
            if match:
                lines[first] = f"{int(match[1]) + item.quantity} {match[2]}"
    lines[last:last] = [f"{item.quantity} {item.name}" for item in additions.values()]
    return "\n".join(lines)


def _safe_float(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        return 0.0


def _has_tribal_support(deck: list[ResolvedEntry], scoring: dict[str, Any]) -> bool:
    subtype_counts: Counter[str] = Counter()
    ignored = {"Creature", "Legendary", "Artifact", "Enchantment", "Token"}
    for item in deck:
        if "Creature" not in item.card.front_type:
            continue
        tail = item.card.front_type.split("—", 1)[-1]
        for subtype in tail.split():
            if subtype not in ignored:
                subtype_counts[subtype] += item.entry.quantity
    return bool(subtype_counts and max(subtype_counts.values()) >= scoring["limits"]["tribal_card_threshold"])
