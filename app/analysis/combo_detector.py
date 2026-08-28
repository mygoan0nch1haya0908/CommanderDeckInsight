import json
from pathlib import Path
from typing import Any

from app.models import ComboMatch, ResolvedEntry

DEFAULT_COMBO_PATH = Path(__file__).parents[1] / "config" / "combos.json"
LOCAL_COMBO_PATH = Path(__file__).parents[1] / "config" / "combos.local.json"
VALID_CATEGORIES = {"infinite", "direct_win", "alternate_win", "synergy"}


def load_combo_config(path: str | Path = DEFAULT_COMBO_PATH) -> dict[str, Any]:
    primary = json.loads(Path(path).read_text(encoding="utf-8"))
    if Path(path) == DEFAULT_COMBO_PATH and LOCAL_COMBO_PATH.exists():
        return merge_combo_configs(primary, json.loads(LOCAL_COMBO_PATH.read_text(encoding="utf-8")))
    return primary


def merge_combo_configs(*configs: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, dict[str, Any]] = {}
    for config in configs:
        for item in config.get("combos", []):
            merged[item["id"]] = item
    return {"version": max((int(config.get("version", 1)) for config in configs), default=1), "combos": list(merged.values())}


def detect_combos(
    deck: list[ResolvedEntry],
    commanders: list[ResolvedEntry],
    config: dict[str, Any],
) -> tuple[list[ComboMatch], list[ComboMatch]]:
    """仅匹配策划库中的确定组件，不从文本猜测无限循环。"""
    deck_names = {item.card.name.casefold(): item.card.name for item in deck}
    commander_names = {item.card.name.casefold(): item.card.name for item in commanders}
    all_names = deck_names | commander_names
    complete: list[ComboMatch] = []
    near: list[ComboMatch] = []

    for definition in config.get("combos", []):
        if definition["category"] not in VALID_CATEGORIES:
            raise ValueError(f"未知 Combo 类别：{definition['category']}")
        required = tuple(definition["required_cards"])
        present = tuple(name for name in required if name.casefold() in all_names)
        missing = tuple(name for name in required if name.casefold() not in all_names)
        commander_participates = any(name.casefold() in commander_names for name in required)

        # 需要 Commander 的条目，组件必须确实位于 Commander 区。
        commander_requirement_met = not definition.get("requires_commander", False) or commander_participates
        match = ComboMatch(
            combo_id=definition["id"], name=definition["name"], category=definition["category"],
            required_cards=required, present_cards=present, missing_cards=missing,
            commander_participates=commander_participates,
            total_mana=int(definition["total_mana"]), colors=tuple(definition.get("colors", [])),
            zones=tuple(definition.get("zones", [])), prerequisites=tuple(definition.get("prerequisites", [])),
            is_infinite=bool(definition["is_infinite"]), wins_directly=bool(definition["wins_directly"]),
            win_method=definition.get("win_method", ""), description=definition["description"],
            earliest_turn=int(definition["earliest_turn"]), confidence=definition.get("confidence", "high"),
            evidence="牌表包含策划 Combo 库列出的全部必需组件。" if not missing else "牌表包含部分必需组件。",
        )
        if not missing and commander_requirement_met:
            complete.append(match)
        elif present and len(missing) == 1:
            near.append(match)

    return complete, near
