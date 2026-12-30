import re

from app.card_names import clean_text, exported_name
from app.models import DeckEntry, ParseIssue, ParseResult

ENTRY_PATTERN = re.compile(r"^(\d+)(?:\s*[xX×]\s+|[xX×](?=\S)|\s+)(.+)$")
COMMAND = re.compile(r"commanders?|command zone|指挥官|指揮官|主将|主將", re.I)
MAIN = re.compile(r"deck|main(?: ?board| ?deck)?|主牌(?:区|區)?|牌组|牌組", re.I)
CARD_GROUP = re.compile(r"creatures?|lands?|artifacts?|enchantments?|instants?|sorcer(?:y|ies)|"
                        r"planeswalkers?|battles?|spells?|地牌|生物", re.I)
EXCLUDED = re.compile(r"sb|side ?board|maybe ?board|considering|tokens?|companions?|attractions?|stickers?|"
                      r"备牌(?:区)?|備牌(?:區)?|备选|備選|行侣|行侶|衍生物", re.I)
INLINE_COMMAND = re.compile(r"\*(?:cmdr|commander)\*", re.I)
OUTSIDE_PREFIX = re.compile(rf"^(?:{EXCLUDED.pattern})\s*:", re.I)
TAG = re.compile(r"\[([^\[\]]+)\]|(?:^|\s)#!?([^\s#]+)")
SECTION_COUNT = re.compile(
    r"(?:[\[(]\s*(\d{1,6})\s*(?:cards?|张)?\s*[\])]|(?:[:—-]\s*|\s+)(\d{1,6})\s*(?:cards?|张)?)$"
)
COMMAND_PREFIX = re.compile(rf"^(?:{COMMAND.pattern})\s*:\s*", re.I)
BULLET = re.compile(r"^[-•]\s+")


def _section(line: str) -> tuple[str, int | None]:
    title = line.strip(" #/:-—=").casefold()
    if title.startswith("[") and title.endswith("]"):
        title = title[1:-1].strip()
    count = None
    if match := SECTION_COUNT.search(title):
        count = int(match[1] or match[2])
        title = title[:match.start()].strip(" []:—-")
    return title, count


def _row_section(line: str) -> str:
    if OUTSIDE_PREFIX.match(line):
        return "outside"
    command = bool(INLINE_COMMAND.search(line))
    for match in TAG.finditer(line):
        for tag in (match[1] or match[2]).split(","):
            label = tag.partition("{")[0].strip()
            if EXCLUDED.fullmatch(label):
                return "outside"
            if COMMAND.fullmatch(label):
                command = True
    return "command" if command else "main"


def _quantity(text: str) -> int:
    # 不将异常长的数字交给 int 或后续抽样。
    return int(text) if len(text) <= 6 else 0


def _add_commander(result: ParseResult, name: str, number: int, raw: str) -> None:
    if any(e.name.casefold() == name.casefold() for e in result.commanders):
        result.issues.append(ParseIssue(number, raw, "Commander 重复输入。"))
    elif len(result.commanders) >= 2:
        result.issues.append(ParseIssue(number, raw, "Commander 最多填写两名。"))
    else:
        result.commanders.append(DeckEntry(name, 1, (number,)))


def parse_decklist(text: str) -> ParseResult:
    """先识别分区，保留原行号，再单独合并主牌。"""
    result = ParseResult()
    section = "main"
    remaining_commanders = None
    rows = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = clean_text(raw)
        if not line:
            if section == "command" and result.commanders and remaining_commanders is None:
                section = "main"
            continue
        title, count = _section(line)
        if COMMAND.fullmatch(title):
            section = "command" if count != 0 else "main"
            remaining_commanders = count
            continue
        if EXCLUDED.fullmatch(title):
            section = "outside"
            result.ignored_sections.append(title)
            continue
        if MAIN.fullmatch(title):
            section = "main"
            continue
        # 类别标题只在牌组内分组，不能结束已排除的分区。
        if section == "outside":
            continue
        if CARD_GROUP.fullmatch(title):
            section = "main"
            continue
        if line.startswith(("//", "#", ";")):
            continue
        marked = _row_section(line)
        if marked == "outside":
            result.ignored_sections.append("非主牌标记")
            continue

        line = BULLET.sub("", line)
        line, prefixed = COMMAND_PREFIX.subn("", line)
        command = section == "command" or prefixed or marked == "command"
        match = ENTRY_PATTERN.fullmatch(line)
        if match:
            quantity, value = _quantity(match[1]), match[2]
        elif re.match(r"^[+-]?\d+(?:\s*[xX×])?(?:$|\s|\.)", line):
            quantity, value = 0, ""
        else:
            quantity, value = 1, line
        name = exported_name(value)
        if quantity < 1 or (command and quantity != 1):
            result.issues.append(ParseIssue(number, raw, "数量无效，须为正整数且每名指挥官只能有一张。"))
        elif not name:
            result.issues.append(ParseIssue(number, raw, "缺少卡牌名称。"))
        elif command:
            _add_commander(result, name, number, raw)
            if section == "command" and remaining_commanders is not None:
                remaining_commanders -= 1
                if remaining_commanders == 0:
                    section = "main"
        else:
            rows.append((name, quantity, number, raw, bool(match)))

    # 整份主牌均省略数量时默认每行一张。混合格式保留漏写数量的警告。
    numbered = any(row[4] for row in rows) or any(issue.raw_line.strip()[:1].isdigit() for issue in result.issues)
    aggregated: dict[str, DeckEntry] = {}
    for name, quantity, number, raw, has_count in rows:
        if numbered and not has_count:
            result.issues.append(ParseIssue(number, raw, "缺少数量，请使用“1 Card Name”格式。"))
            continue
        key = name.casefold()
        existing = aggregated.get(key, DeckEntry(name, 0))
        aggregated[key] = DeckEntry(existing.name, existing.quantity + quantity, (*existing.lines, number))
    result.entries = list(aggregated.values())
    result.duplicate_names = [entry.name for entry in result.entries if len(entry.lines) > 1]
    result.ignored_sections = list(dict.fromkeys(result.ignored_sections))
    result.issues.sort(key=lambda issue: issue.line_number)
    return result


def parse_commanders(text: str, *, allow_export: bool = False) -> ParseResult:
    """手工录入默认无数量，网页粘贴允许携带导出的单张数量。"""
    result = ParseResult()
    for number, raw in enumerate(text.splitlines(), 1):
        line = clean_text(raw)
        title, _ = _section(line)
        if EXCLUDED.fullmatch(title) or MAIN.fullmatch(title):
            break
        if not line or COMMAND.fullmatch(title) or line.startswith(("//", "#", ";")) or _row_section(line) == "outside":
            continue
        line = COMMAND_PREFIX.sub("", BULLET.sub("", line))
        match = ENTRY_PATTERN.fullmatch(line)
        if match and (not allow_export or _quantity(match[1]) != 1):
            result.issues.append(ParseIssue(number, raw, "Commander 应单独填写，每名一张。"))
            continue
        name = exported_name(match[2] if match else line)
        if not name or re.fullmatch(r"\d+[xX×]?", name):
            result.issues.append(ParseIssue(number, raw, "指挥官卡名无效。"))
            continue
        _add_commander(result, name, number, raw)
    result.entries = result.commanders
    return result
