import json
from pathlib import Path
from typing import Any

from app.models import ComboMatch, PowerScore, ResolvedEntry, ScoreDimension, WinTurnEstimate

DEFAULT_POWER_PATH = Path(__file__).parents[1] / "config" / "scoring_weights.json"


def load_power_config(path: str | Path = DEFAULT_POWER_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def score_power(tag_counts: dict[str, int], combos: list[ComboMatch], win_turn: WinTurnEstimate,
                statistics: dict[str, object], deck: list[ResolvedEntry], commanders: list[ResolvedEntry],
                config: dict[str, Any]) -> PowerScore:
    thresholds = config["thresholds"]
    winning = [item for item in combos if item.wins_directly]
    tapped = sum(item.entry.quantity for item in deck if "Land" in item.card.type_line and "enters tapped" in item.card.oracle_text.casefold())
    lands = int(statistics.get("land_count", 0))
    values = {
        "fast_mana": _ratio(tag_counts.get("fast_mana", 0), thresholds["fast_mana"]),
        "tutors": _ratio(tag_counts.get("tutor", 0), thresholds["tutors"]),
        "combo": min(10.0, len(winning) * 3.5 + sum(item.is_infinite for item in winning) * 2),
        "win_turn": 0.0 if not win_turn.available else max(0.0, min(10.0, (11 - win_turn.expected_range[0]) * 1.25)),
        "interaction": _ratio(sum(tag_counts.get(key, 0) for key in ("targeted_removal", "board_wipe", "counterspell")), thresholds["interaction"]),
        "card_advantage": _ratio(tag_counts.get("card_draw", 0) + tag_counts.get("card_selection", 0), thresholds["card_advantage"]),
        "ramp": _ratio(tag_counts.get("ramp", 0), thresholds["ramp"]),
        "mana_curve": max(0.0, min(10.0, 10 - abs(float(statistics.get("average_mana_value", 0)) - config["targets"]["average_mana_value"]) * 3)),
        "land_base": max(0.0, min(10.0, 10 - abs(lands - config["targets"]["land_count"]) * 0.7 - (tapped / lands * 10 if lands else 5))),
        "commander_synergy": min(10.0, 3 + sum(item.commander_participates for item in combos) * 3),
        "redundancy": min(10.0, len(winning) * 4),
        "consistency": _ratio(sum(tag_counts.get(key, 0) for key in ("tutor", "card_draw", "card_selection")), thresholds["consistency"]),
        "protection": _ratio(tag_counts.get("protection", 0), thresholds["protection"]),
        "stax": _ratio(tag_counts.get("stax", 0), thresholds["stax"]),
    }
    dimensions = []
    for key, spec in config["dimensions"].items():
        score = round(values[key], 2)
        weight = float(spec["weight"])
        dimensions.append(ScoreDimension(key, spec["label"], score, weight, round(score * weight, 3), _explain(key, score)))
    weight_total = sum(item.weight for item in dimensions)
    raw = sum(item.contribution for item in dimensions) / weight_total
    final = round(max(1.0, min(10.0, 1 + raw * 0.9)), 1)
    increases = tuple(item.explanation for item in dimensions if item.score >= 7)
    decreases = tuple(item.explanation for item in dimensions if item.score <= 3)
    return PowerScore(final, round(raw, 2), tuple(dimensions), increases, decreases,
                      "Power Level 是项目自定义的确定性启发式估算，不是客观真理或比赛结果预测。")


def _ratio(value: int, maximum: float) -> float:
    return min(10.0, value / maximum * 10) if maximum else 0.0


def _explain(key: str, score: float) -> str:
    labels = {
        "fast_mana":"快速法术力密度", "tutors":"导师密度", "combo":"可靠 Combo 数量与性质",
        "win_turn":"Goldfish 制胜速度", "interaction":"互动密度", "card_advantage":"抓牌与筛选",
        "ramp":"法术力加速密度", "mana_curve":"法术力曲线", "land_base":"土地数量与速度",
        "commander_synergy":"Commander 与已知路线协同", "redundancy":"制胜路线冗余",
        "consistency":"导师、抓牌与筛选的一致性", "protection":"保护手段", "stax":"资源限制压力",
    }
    return f"{labels[key]}原始分为 {score:.1f}/10。"
