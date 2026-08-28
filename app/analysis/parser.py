import re

from app.models import DeckEntry, ParseIssue, ParseResult

ENTRY_PATTERN = re.compile(r"^\s*(\d+)\s*[xX]?\s+(.+?)\s*$")
SECTION_PATTERN = re.compile(r"^\s*(commander|commanders|deck|mainboard|main deck|creatures?|lands?|artifacts?|enchantments?|instants?|sorceries?|planeswalkers?|sideboard|maybeboard)\s*:?\s*$", re.IGNORECASE)


def parse_decklist(text: str) -> ParseResult:
    """解析牌表并合并重复卡名，同时保留原始问题行。"""
    aggregated: dict[str, dict[str, object]] = {}
    issues: list[ParseIssue] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or SECTION_PATTERN.match(stripped):
            continue
        match = ENTRY_PATTERN.match(raw_line)
        if not match:
            issues.append(ParseIssue(line_number, raw_line, "无法识别此行，请使用“1 Card Name”格式。"))
            continue
        quantity, name = int(match.group(1)), match.group(2).strip()
        if quantity <= 0:
            issues.append(ParseIssue(line_number, raw_line, "数量必须大于 0。"))
            continue
        key = name.casefold()
        item = aggregated.setdefault(key, {"name": name, "quantity": 0, "lines": []})
        item["quantity"] = int(item["quantity"]) + quantity
        item["lines"].append(line_number)  # type: ignore[union-attr]
    entries = [DeckEntry(str(i["name"]), int(i["quantity"]), tuple(i["lines"])) for i in aggregated.values()]
    return ParseResult(entries, issues, [entry.name for entry in entries if len(entry.lines) > 1])


def parse_commanders(text: str) -> ParseResult:
    """Commander 输入每行一张牌，不带数量。"""
    entries: list[DeckEntry] = []
    issues: list[ParseIssue] = []
    seen: set[str] = set()
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        name = raw_line.strip()
        if not name:
            continue
        if ENTRY_PATTERN.match(name):
            issues.append(ParseIssue(line_number, raw_line, "Commander 输入框每行只填写卡名，不要填写数量。"))
            continue
        if name.casefold() in seen:
            issues.append(ParseIssue(line_number, raw_line, "Commander 重复输入。"))
            continue
        seen.add(name.casefold())
        entries.append(DeckEntry(name, 1, (line_number,)))
    if len(entries) > 2:
        issues.append(ParseIssue(0, "", "Commander 最多填写两名。"))
    return ParseResult(entries[:2], issues)
