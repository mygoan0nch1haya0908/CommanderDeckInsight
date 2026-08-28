import re
from collections import Counter

from app.models import ResolvedEntry

COLORS = ("W", "U", "B", "R", "G")
CARD_TYPES = ("Creature", "Instant", "Sorcery", "Artifact", "Enchantment", "Planeswalker", "Land")


def calculate_statistics(deck: list[ResolvedEntry], commanders: list[ResolvedEntry]) -> dict[str, object]:
    all_cards = deck + commanders
    total = sum(item.entry.quantity for item in all_cards)
    land_count = sum(item.entry.quantity for item in all_cards if "Land" in item.card.type_line)
    nonlands = [item for item in all_cards if "Land" not in item.card.type_line]
    nonland_count = sum(item.entry.quantity for item in nonlands)
    mana_sum = sum(item.card.mana_value * item.entry.quantity for item in nonlands)
    curve: Counter[str] = Counter()
    colors: Counter[str] = Counter()
    pips: Counter[str] = Counter()
    types: Counter[str] = Counter()
    for item in all_cards:
        quantity = item.entry.quantity
        if "Land" not in item.card.type_line:
            bucket = "7+" if item.card.mana_value >= 7 else str(int(item.card.mana_value))
            curve[bucket] += quantity
        for color in item.card.color_identity:
            colors[color] += quantity
        for color in COLORS:
            pips[color] += len(re.findall(rf"\{{{color}(?:/[^}}]+)?\}}", item.card.mana_cost)) * quantity
        for card_type in CARD_TYPES:
            if card_type in item.card.type_line:
                types[card_type] += quantity
    return {
        "total_cards": total, "land_count": land_count, "nonland_count": nonland_count,
        "average_mana_value": round(mana_sum / nonland_count, 2) if nonland_count else 0,
        "mana_curve": {str(i): curve[str(i)] for i in range(7)} | {"7+": curve["7+"]},
        "color_distribution": {color: colors[color] for color in COLORS},
        "colored_pips": {color: pips[color] for color in COLORS},
        "type_distribution": {card_type: types[card_type] for card_type in CARD_TYPES},
    }
