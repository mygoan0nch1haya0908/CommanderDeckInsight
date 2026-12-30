"""按实际目标与送达区域评估导师。一个检索效果不会按命中组件数重复计分。"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.models import CardClassification, CardData, ComboMatch, ResolvedEntry

DEFAULT_PATH = Path(__file__).parents[1] / "config" / "tutors.json"
COLORS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
LAND_TYPES = {"land", "lands", "nonbasic", "basic", "snow", "plains", "island", "swamp",
              "mountain", "forest", "gate", "desert", "locus", "wastes", "or", "and"}
SEARCH = re.compile(
    r"search your library(?: and/or graveyard)? for (.+?)"
    r"(?=\.(?:\s|$)|\n|(?:, | and )(?:then |and )?(?:put|reveal|shuffle|exile|show)\b|$)", re.I
)
PREFIX = re.compile(r"^(?:(?:up to )?(?:an?|one|two|three|four|x|\d+) )?")


def load_tutor_config(path: str | Path = DEFAULT_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class TutorCard:
    name: str
    quantity: int
    scope: str
    destination: str
    zones: tuple[str, ...]
    targets: tuple[str, ...]
    effective: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class RouteAccess:
    combo_id: str
    name: str
    required: tuple[str, ...]
    covered: tuple[str, ...]
    effective: float
    hits: tuple[str, ...]


@dataclass(frozen=True)
class TutorAnalysis:
    count: int
    effective: float
    cards: tuple[TutorCard, ...]
    routes: tuple[RouteAccess, ...]

    def for_route(self, combo_id: str) -> RouteAccess | None:
        return next((route for route in self.routes if route.combo_id == combo_id), None)


def search_clauses(text: str) -> list[re.Match[str]]:
    """只认搜自己的牌库，过滤包括搜寻地类别在内的纯找地效果。"""
    clauses = []
    for match in SEARCH.finditer(text):
        prefix = text[:match.start()].casefold()
        if re.search(r"\b(?:opponent|player|opponents|players) (?:may |can |must )?$", prefix):
            continue
        scope = PREFIX.sub("", match[1].casefold())
        words = set(re.findall(r"\w+", re.split(r"\bcards?\b", scope)[0]))
        if words and words <= LAND_TYPES:
            continue
        clauses.append(match)
    return clauses


def _matches(scope: str, card: CardData) -> bool:
    """只放行能核实的限制。无法解析的附加条件不能退化成任意牌。"""
    request = PREFIX.sub("", scope.casefold())
    if named := re.fullmatch(r"card named (.+)", request):
        return card.name.casefold() == named[1]
    if " or " in request:
        request = re.sub(r", (?:or )?", " or ", request)
    match = re.fullmatch(r"(?:(.+?) )?cards?(?: with (mana value|power) (\d+)( or less| or greater)?)?", request)
    if not match:
        return False
    if match[2]:
        if match[2] == "power" and not str(card.power).isdigit():
            return False
        number = card.mana_value if match[2] == "mana value" else int(card.power)
        limit = int(match[3])
        if not {" or less": number <= limit, " or greater": number >= limit, None: number == limit}[match[4]]:
            return False

    types = set(card.front_type.casefold().split())

    def has(word: str) -> bool:
        if word in COLORS:
            return COLORS[word] in card.colors
        if word == "nonland":
            return "land" not in types
        if word == "permanent":
            return bool(types & {"creature", "artifact", "enchantment", "planeswalker", "battle", "land"})
        return word in types

    return not match[1] or any(all(has(word) for word in option.split()) for option in match[1].split(" or "))


def _destination(text: str) -> str:
    for key, pattern in (
        ("battlefield", r"onto the battlefield"),
        ("hand", r"into (?:your|its owner's) hand"),
        ("top", r"on top of (?:it|your library)|on top\b"),
        ("graveyard", r"into (?:your|the) graveyard"),
    ):
        if re.search(pattern, text):
            return key
    return "unknown"


def _evaluate(item: ResolvedEntry, library: list[CardData], commander: bool,
              config: dict[str, Any], clause: re.Match[str] | None) -> TutorCard:
    card = item.card
    scope = clause[1] if clause else ""
    prefix = card.front_text[:clause.start()].split("\n")[-1].casefold() if clause else ""
    suffix = card.front_text[clause.end():].split("\n")[0].casefold() if clause else ""
    # 多段搜寻只读取本段的去向。
    suffix = suffix.partition("search your library")[0]
    dest = _destination(suffix)
    spec = config["destinations"][dest]
    cost = int(card.mana_value)
    notes = []
    constraint = scope.casefold()
    if "mana value x or less" in constraint:
        cost += config["assumed_x"]
        constraint = constraint.replace("mana value x", f"mana value {config['assumed_x']}")
        notes.append(f"假设支付 X = {config['assumed_x']}")
    targets = tuple(sorted({target.name for target in library
                            if target.name != card.name and _matches(constraint, target)
                            and (dest != "battlefield" or _matches("a permanent card", target))}))
    activated = ":" in prefix
    if activated:
        symbols = re.findall(r"\{([^}]+)\}", prefix.split(":")[0])
        cost += sum(int(s) if s.isdigit() else 1 for s in symbols if s not in ("t", "q", "x"))
    curve = config["mana_factors"]
    factor = curve[min(max(cost, 0), len(curve) - 1)]
    reasons = notes + [f"费用 {cost} ×{factor:g}", f"{spec['label']} ×{spec['factor']:g}"]
    factor *= spec["factor"]
    conditional = re.search(r"\b(if|when|whenever|sacrifice|discard|unless)\b|\{x\}", prefix + card.mana_cost.casefold())
    one_use = r"(?:sacrifice|exile|discard) (?:this\b|~|" + re.escape(card.name.casefold()) + r")"
    repeatable = activated and not re.search(one_use, prefix)
    for applies, key, label in (
        (PREFIX.sub("", scope.casefold()) not in {"card", "cards"}, "restricted", "受限检索"),
        ("Instant" in card.front_type, "instant", "瞬间"),
        (conditional, "conditional", "额外条件"),
        (repeatable, "repeatable", "可重复起动"),
        (commander, "command_zone", "命令区可用"),
    ):
        if applies:
            reasons.append(f"{label} ×{config[key]:g}")
            factor *= config[key]
    if not targets:
        factor = 0
        reasons.append("无可核实目标，按 0 计")
    return TutorCard(card.name, item.entry.quantity, scope or "检索范围不明", spec["label"],
                     tuple(spec["zones"]), targets, round(factor * item.entry.quantity, 3), tuple(reasons))


def _route_access(route: ComboMatch, cards: tuple[TutorCard, ...], commanders: set[str]) -> RouteAccess:
    required = route.library_requirements(commanders)
    components = {name.casefold() for name in required}
    covered: set[str] = set()
    hits = []
    total = 0.0
    for card in cards:
        if not set(card.zones).intersection(route.zones) or card.name.casefold() in components:
            continue
        names = {name.casefold() for name in card.targets}
        found = [name for name in required if name.casefold() in names]
        if found:
            covered.update(found)
            units = card.effective * len(found) / len(required)
            total += units
            hits.append(f"{card.name} → {'、'.join(found)}（{units:.2f}）")
    return RouteAccess(route.combo_id, route.name, required, tuple(sorted(covered)), round(total, 3), tuple(hits))


def analyze_tutors(deck: list[ResolvedEntry], commanders: list[ResolvedEntry],
                   classifications: list[CardClassification], combos: list[ComboMatch],
                   config: dict[str, Any]) -> TutorAnalysis:
    tagged = {c.card_name for c in classifications if any(t.key == "tutor" for t in c.tags)}
    command_names = {item.card.name.casefold() for item in commanders}
    library = [item.card for item in deck if item.card.name.casefold() not in command_names]
    cards = []
    for item in commanders + deck:
        if item.card.name not in tagged:
            continue
        clauses = search_clauses(item.card.front_text)
        options = [_evaluate(item, library, item.card.name.casefold() in command_names, config, clause)
                   for clause in clauses or [None]]
        cards.append(max(options, key=lambda c: c.effective))
    ordered = tuple(sorted(cards, key=lambda c: (-c.effective, c.name)))
    routes = tuple(_route_access(route, ordered, command_names) for route in combos if route.is_win_route)
    return TutorAnalysis(sum(c.quantity for c in ordered), round(sum(c.effective for c in ordered), 3), ordered, routes)
