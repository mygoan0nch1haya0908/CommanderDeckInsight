import re
from collections import Counter
from typing import Any

from app.models import ResolvedEntry

COLORS = ("W", "U", "B", "R", "G", "C")
PIP_PATTERN = re.compile(r"\{([^}]+)\}")


def calculate_weighted_demand(entries: list[ResolvedEntry], config: dict[str, Any]) -> dict[str, float]:
    """统计色点；低费牌的颜色需求获得更高权重。"""
    demand: Counter[str] = Counter()
    early_ceiling = float(config["demand"]["early_mana_value_ceiling"])
    early_bonus = float(config["demand"]["early_weight_per_turn"])
    for item in entries:
        if "Land" in item.card.front_type:
            continue
        weight = 1 + max(0.0, early_ceiling - item.card.mana_value) * early_bonus
        for symbol in PIP_PATTERN.findall(item.card.mana_cost.upper()):
            parts = symbol.split("/")
            colored = [part for part in parts if part in COLORS]
            if not colored:
                continue
            share = weight / len(colored)
            for color in colored:
                demand[color] += share * item.entry.quantity
    return {color: round(demand[color], 2) for color in COLORS}


def land_produced_colors(item: ResolvedEntry, commander_colors: set[str]) -> set[str]:
    colors = set(item.card.produced_mana)
    text = item.card.front_text.casefold()
    if "any color" in text:
        colors |= commander_colors
    type_line = item.card.front_type
    for basic_type, color in (("Plains", "W"), ("Island", "U"), ("Swamp", "B"), ("Mountain", "R"), ("Forest", "G"), ("Wastes", "C")):
        if basic_type in type_line or item.card.name == basic_type:
            colors.add(color)
    return colors & (commander_colors | {"C"})


def analyze_existing_sources(entries: list[ResolvedEntry], commander_colors: set[str]) -> dict[str, int]:
    sources: Counter[str] = Counter()
    for item in entries:
        if "Land" not in item.card.front_type:
            continue
        for color in land_produced_colors(item, commander_colors):
            sources[color] += item.entry.quantity
    return {color: sources[color] for color in COLORS}


def is_fetch_land(item: ResolvedEntry) -> bool:
    text = item.card.front_text.casefold()
    return "Land" in item.card.front_type and bool(re.search(
        r"search your library for [^.\n]*?\b(?:land|plains|island|swamp|mountain|forest)\b[^.\n]*?\bcards?\b", text
    ))


def fetch_land_types(item: ResolvedEntry) -> set[str]:
    text = item.card.front_text
    return {land_type for land_type in ("Plains", "Island", "Swamp", "Mountain", "Forest") if land_type in text}


def is_tapped_land(item: ResolvedEntry) -> bool:
    return "enters tapped" in item.card.front_text.casefold()
