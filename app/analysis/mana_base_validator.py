from collections import Counter

from app.models import LandRecommendation, ResolvedEntry

BASIC_LANDS = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}


def validate_land_plan(
    deck: list[ResolvedEntry],
    commanders: list[ResolvedEntry],
    recommendations: list[LandRecommendation],
) -> tuple[bool, tuple[str, ...]]:
    errors: list[str] = []
    total = sum(item.entry.quantity for item in deck) + len(commanders) + sum(item.quantity for item in recommendations)
    if total != 100:
        errors.append(f"应用后总数为 {total}，不是 100。")
    commander_colors = {color for item in commanders for color in item.card.color_identity}
    existing_nonbasics = {item.card.name.casefold() for item in deck if "Land" in item.card.front_type and item.card.name not in BASIC_LANDS}
    counts: Counter[str] = Counter()
    for item in recommendations:
        counts[item.name] += item.quantity
        if set(item.colors) - (commander_colors | {"C"}):
            errors.append(f"{item.name} 超出 Commander 颜色标识。")
        if item.name not in BASIC_LANDS and item.name.casefold() in existing_nonbasics:
            errors.append(f"非基本地 {item.name} 已存在于牌表。")
    for name, quantity in counts.items():
        if name not in BASIC_LANDS and quantity > 1:
            errors.append(f"非基本地 {name} 推荐了 {quantity} 张。")
    return not errors, tuple(errors)
