from app.models import AnalysisIssue, ResolvedEntry

BASIC_LANDS = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}


def check_legality(commanders: list[ResolvedEntry], deck: list[ResolvedEntry], unresolved: list[str], duplicate_inputs: list[str]) -> list[AnalysisIssue]:
    """执行有限且透明的基础 Commander 合法性检查。"""
    issues: list[AnalysisIssue] = []
    if not commanders:
        issues.append(AnalysisIssue("error", "missing_commander", "未提供 Commander。"))
    elif len(commanders) > 2:
        issues.append(AnalysisIssue("error", "too_many_commanders", "Commander 数量不能超过两名。"))

    total = sum(item.entry.quantity for item in deck) + sum(item.entry.quantity for item in commanders)
    if total != 100:
        issues.append(AnalysisIssue("warning", "deck_size", f"当前总张数为 {total}，Commander 牌组通常应为 100 张（包含 Commander）。"))

    commander_colors = {color for item in commanders for color in item.card.color_identity}
    for item in deck:
        outside = set(item.card.color_identity) - commander_colors
        if outside:
            issues.append(AnalysisIssue("error", "color_identity", f"{item.card.name} 含有 Commander 颜色标识之外的颜色：{', '.join(sorted(outside))}。"))
        if item.entry.quantity > 1 and item.card.name not in BASIC_LANDS:
            issues.append(AnalysisIssue("error", "singleton", f"{item.card.name} 数量为 {item.entry.quantity}；Phase 1 仅豁免六种基本地。"))

    deck_names = {item.card.name.casefold() for item in deck}
    for commander in commanders:
        if commander.card.name.casefold() in deck_names:
            issues.append(AnalysisIssue("error", "commander_in_deck", f"Commander {commander.card.name} 同时出现在主牌表中。"))
    for name in duplicate_inputs:
        issues.append(AnalysisIssue("warning", "duplicate_input", f"{name} 在输入中出现多次，数量已合并。"))
    for name in unresolved:
        issues.append(AnalysisIssue("error", "unresolved_card", f"无法识别卡牌：{name}。"))
    return issues
