import copy
import json
from typing import Any

from app.card_names import normalize_name


class CustomizationError(ValueError):
    pass


def apply_customization(tag_config: dict[str, Any], power_config: dict[str, Any], raw: str):
    """创建仅用于当前分析的配置副本。"""
    tags = copy.deepcopy(tag_config)
    power = copy.deepcopy(power_config)
    if not raw.strip():
        return tags, power, ()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CustomizationError(f"自定义配置不是有效 JSON（第 {exc.lineno} 行）。") from exc
    except (ValueError, RecursionError) as exc:
        raise CustomizationError("自定义配置的数字过大或嵌套过深。") from exc
    if not isinstance(payload, dict):
        raise CustomizationError("自定义配置必须是 JSON 对象。")
    unknown_sections = set(payload) - {"power_weights", "tag_overrides"}
    if unknown_sections:
        raise CustomizationError(f"未知配置项：{', '.join(sorted(unknown_sections))}。")

    weights = payload.get("power_weights", {})
    if not isinstance(weights, dict):
        raise CustomizationError("power_weights 必须是以评分维度为键的对象。")
    for key, value in weights.items():
        if key not in power["dimensions"]:
            raise CustomizationError(f"未知评分维度：{key}。")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise CustomizationError(f"{key} 的权重必须是 0 到 1 之间的数字。")
        power["dimensions"][key]["weight"] = float(value)
    if not sum(float(item["weight"]) for item in power["dimensions"].values()):
        raise CustomizationError("Power 权重不能全部为 0。")

    overrides = payload.get("tag_overrides", {})
    if not isinstance(overrides, dict):
        raise CustomizationError("tag_overrides 必须是以卡名为键的对象。")
    for card_name, spec in overrides.items():
        if not isinstance(card_name, str) or not card_name.strip() or not isinstance(spec, dict):
            raise CustomizationError("每个标签覆盖都必须包含有效卡名和对象配置。")
        add = spec.get("add", [])
        remove = spec.get("remove", [])
        if not isinstance(add, list) or not isinstance(remove, list):
            raise CustomizationError(f"{card_name} 的 add/remove 必须是数组。")
        if not all(isinstance(key, str) for key in add + remove):
            raise CustomizationError(f"{card_name} 的标签必须使用文字键名。")
        unknown_tags = (set(add) | set(remove)) - set(tags["tags"])
        if unknown_tags:
            raise CustomizationError(f"{card_name} 使用了未知标签：{', '.join(sorted(unknown_tags))}。")
        entry = tags.setdefault("curated_cards", {}).setdefault(normalize_name(card_name).casefold(), {"add": [], "remove": []})
        if set(add) & set(remove):
            raise CustomizationError(f"{card_name} 的同一标签不能同时增加和移除。")
        entry["remove"] = [key for key in dict.fromkeys([*entry.get("remove", []), *remove]) if key not in add]
        entry["add"] = [item for item in entry.get("add", []) if item["tag"] not in remove]
        existing = {item["tag"] for item in entry.get("add", [])}
        entry["add"].extend({"tag": key, "reason": "用户本次分析的自定义标签。", "confidence": "high"}
                            for key in add if key not in existing)
    return tags, power, ("已应用本次分析的自定义标签/权重；配置未保存。",)
