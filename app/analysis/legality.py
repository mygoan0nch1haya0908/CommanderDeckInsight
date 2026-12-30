import re

from app.models import AnalysisIssue, CardData, ResolvedEntry

NUMBER_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()


def _copy_limit(card: CardData) -> int | None:
    if {"Basic", "Land"} <= set(card.front_type.split()):
        return None
    name = re.escape(card.name.split(" // ", 1)[0])
    rule = re.search(rf"\ba deck can have (any number of|up to \w+) cards named {name}(?:\.|$)", card.front_text, re.I)
    if rule:
        amount = rule[1].casefold()
        if amount == "any number of":
            return None
        word = amount.split()[-1]
        if word in NUMBER_WORDS:
            return NUMBER_WORDS.index(word)
        if word.isdecimal() and len(word) <= 3:
            return int(word)
    return 1


def _background(card: CardData) -> bool:
    return {"Legendary", "Enchantment", "Background"} <= set(card.front_type.split())


def _commander_type(card: CardData) -> bool:
    types = set(card.front_type.split())
    if "can be your commander" in card.front_text.casefold():
        return True
    if "Legendary" not in types:
        return False
    return "Creature" in types or (bool(types & {"Vehicle", "Spacecraft"}) and card.power is not None)


def _abilities(card: CardData) -> set[str]:
    return {line.partition(" (")[0].strip().casefold() for line in card.front_text.splitlines()}


def partner_pair_supported(commanders: list[ResolvedEntry]) -> bool:
    if len(commanders) != 2:
        return len(commanders) < 2
    a, b = (item.card for item in commanders)
    if a.name.casefold() == b.name.casefold():
        return False
    left, right = _abilities(a), _abilities(b)
    if left & right & {"partner", "friends forever"}:
        return True
    if any(key.startswith("partner—") for key in left & right):
        return True
    if (f"partner with {b.name.split(' // ')[0].casefold()}" in left
            and f"partner with {a.name.split(' // ')[0].casefold()}" in right):
        return True
    for abilities, other in ((left, b), (right, a)):
        if "choose a background" in abilities and _background(other):
            return True
        if "doctor's companion" in abilities and other.front_type.partition("—")[2].strip() == "Time Lord Doctor":
            return True
    return False


def check_legality(commanders: list[ResolvedEntry], deck: list[ResolvedEntry], unresolved: list[str],
                   duplicate_inputs: list[str]) -> list[AnalysisIssue]:
    """执行有限且透明的基础 Commander 合法性检查。"""
    issues: list[AnalysisIssue] = []
    if not commanders:
        issues.append(AnalysisIssue("error", "missing_commander", "未提供可识别的指挥官。"))
    elif len(commanders) > 2:
        issues.append(AnalysisIssue("error", "too_many_commanders", "指挥官数量不能超过两名。"))
    elif not partner_pair_supported(commanders):
        issues.append(AnalysisIssue("error", "commander_pair", "未能确认两名指挥官的搭档条件，请核对伙伴或背景异能。"))

    command_names = {item.card.name.casefold() for item in commanders}
    for item in commanders:
        if not _commander_type(item.card) and not (len(commanders) == 2 and _background(item.card)):
            issues.append(AnalysisIssue("error", "commander_type", f"未能确认 {item.card.name} 可担任指挥官。"))
    for item in commanders + deck:
        if item.card.legalities.get("commander") in {"banned", "not_legal"}:
            issues.append(AnalysisIssue("error", "format_legality", f"{item.card.name} 在指挥官赛制中禁用或不合法。"))

    total = len(command_names)
    commander_colors = {color for item in commanders for color in item.card.color_identity}
    for item in deck:
        card = item.card
        if card.name.casefold() in command_names:
            issues.append(AnalysisIssue("error", "commander_in_deck", f"指挥官 {card.name} 同时出现在主牌中，仅计入指挥官区。"))
            continue
        total += item.entry.quantity
        outside = set(card.color_identity) - commander_colors
        if commanders and outside:
            issues.append(AnalysisIssue("error", "color_identity", f"{card.name} 含有指挥官颜色标识之外的颜色 {', '.join(sorted(outside))}。"))
        limit = _copy_limit(card)
        if limit is not None and item.entry.quantity > limit:
            issues.append(AnalysisIssue("error", "singleton", f"{card.name} 数量为 {item.entry.quantity}，最多可放 {limit} 张。"))

    if total != 100:
        issues.append(AnalysisIssue("warning", "deck_size", f"当前识别到 {total} 张，指挥官与主牌合计应为 100 张。"))
    for name in duplicate_inputs:
        issues.append(AnalysisIssue("warning", "duplicate_input", f"{name} 在输入中出现多次，数量已合并。"))
    for name in unresolved:
        issues.append(AnalysisIssue("error", "unresolved_card", f"无法识别卡牌 {name}。"))
    return issues
