import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from app.models import CardClassification, SaltContribution, SaltScore

DEFAULT_SALT_PATH = Path(__file__).parents[1] / "config" / "salt_cards.json"


def load_salt_config(path: str | Path = DEFAULT_SALT_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def score_salt(classifications: list[CardClassification], config: dict[str, Any]) -> SaltScore:
    per_card: list[SaltContribution] = []
    tag_totals: Counter[str] = Counter()
    overrides = {key.casefold(): value for key, value in config.get("card_overrides", {}).items()}
    for item in classifications:
        score = 0.0
        reasons: list[str] = []
        for tag in item.tags:
            spec = config["tag_weights"].get(tag.key)
            if spec:
                amount = float(spec["weight"]) * item.quantity
                score += amount
                tag_totals[tag.key] += amount
                reasons.append(spec["reason"])
        override = overrides.get(item.card_name.casefold())
        if override:
            score += float(override["weight"]) * item.quantity
            reasons.append(override["reason"])
        if score:
            per_card.append(SaltContribution(item.card_name, round(score, 2), tuple(dict.fromkeys(reasons))))
    raw = sum(item.score for item in per_card)
    score = round(min(100.0, 100 * (1 - math.exp(-raw / config["compression"]))))
    level = next(item["label"] for item in config["levels"] if score <= item["max"])
    return SaltScore(score, level, round(raw, 2), tuple(sorted(per_card, key=lambda item: (-item.score, item.card_name))[:config["top_cards"]]),
                     dict(tag_totals), "Saltiness 反映项目配置中的主观牌桌体验，不等同于强度，也不是对玩家或牌组的价值判断。")
