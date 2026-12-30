import json
from pathlib import Path
from typing import Any

from app.analysis.combat import CombatAnalysis
from app.analysis.tutors import TutorAnalysis
from app.models import ComboMatch, PowerScore, ResolvedEntry, ScoreDimension, WinTurnEstimate

DEFAULT_POWER_PATH = Path(__file__).parents[1] / "config" / "scoring_weights.json"


def load_power_config(path: str | Path = DEFAULT_POWER_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def score_power(tag_counts: dict[str, int], combos: list[ComboMatch], win_turn: WinTurnEstimate,
                statistics: dict[str, object], deck: list[ResolvedEntry], commanders: list[ResolvedEntry],
                config: dict[str, Any], *, tutors: TutorAnalysis | None = None,
                combat: CombatAnalysis | None = None) -> PowerScore:
    """统一归一化与权重处理。缺少检索或战斗证据时不推测得分。"""
    limits, targets, factors = config["thresholds"], config["targets"], config["factors"]
    winning = [item for item in combos if item.is_win_route]
    infinite = sum(item.is_infinite for item in winning)
    leaders = sum(item.commander_participates for item in combos)
    tapped = sum(item.entry.quantity for item in deck
                 if "Land" in item.card.type_line and "enters tapped" in item.card.oracle_text.casefold())
    lands = int(statistics.get("land_count", 0))
    mv = float(statistics.get("average_mana_value", 0))
    land_penalty = tapped / lands * factors["tapped_penalty"] if lands else factors["no_land_penalty"]
    draw = tag_counts.get("card_draw", 0) + tag_counts.get("card_selection", 0)
    coverage = max((len(r.covered) / len(r.required) for r in tutors.routes if r.required), default=0) if tutors else 0
    units = tutors.effective if tutors else 0
    scores = {}

    def record(key: str, score: float, reason: str) -> None:
        scores[key] = (round(max(0.0, min(10.0, score)), 2), reason)

    def density(key: str, count: float, reason: str) -> None:
        record(key, count / limits[key] * 10 if limits[key] else 0,
               f"{reason}，达到 {limits[key]:g} 计满分。")

    for key in ("fast_mana", "ramp", "protection", "stax"):
        density(key, tag_counts.get(key, 0), f"识别到 {tag_counts.get(key, 0)} 张")
    density("tutors", units, f"导师 {tag_counts.get('tutor', 0)} 张，按费用、范围、去向和实际目标折算为 {units:.2f} 张")
    interaction = sum(tag_counts.get(k, 0) for k in ("targeted_removal", "board_wipe", "counterspell"))
    density("interaction", interaction, f"单体去除、清场和反击标签合计 {interaction}")
    density("card_advantage", draw, f"抓牌与筛选标签合计 {draw}")
    density("consistency", draw + coverage * factors["coverage_bonus"],
            f"抓牌与筛选 {draw}，单条制胜路线最高检索覆盖率 {coverage:.0%} × {factors['coverage_bonus']:g}")
    record("combat", combat.score if combat else 0,
           "单人战斗压力分按回合加权，" + "、".join(
               f"第 {p.turn} 回合 {p.score:g} × {p.weight:.0%}" for p in combat.checkpoints
           ) + "。" if combat else "未提供战斗证据。")
    record("combo", len(winning) * factors["direct_win"] + infinite * factors["infinite_win"],
           f"直接制胜 {len(winning)} 条 × {factors['direct_win']:g}，其中无限组合 {infinite} 条 × {factors['infinite_win']:g}。")
    if win_turn.available:
        start = win_turn.expected_range[0]
        record("win_turn", (factors["speed_baseline"] - start) * factors["speed_per_turn"],
               f"典型范围起点为第 {start} 回合，按（{factors['speed_baseline']} − {start}）× {factors['speed_per_turn']} 计分。")
    else:
        record("win_turn", 0, "没有可核实的整桌制胜路线，速度项暂不加分。")
    record("mana_curve", 10 - abs(mv - targets["average_mana_value"]) * factors["curve_penalty"],
           f"非地均费 {mv:g}，每偏离目标 {targets['average_mana_value']} 一点扣 {factors['curve_penalty']} 分。")
    record("land_base", 10 - abs(lands - targets["land_count"]) * factors["land_penalty"] - land_penalty,
           f"共 {lands} 地，距离目标 {targets['land_count']} 每张扣 {factors['land_penalty']} 分，速度另扣 {land_penalty:.2f} 分。")
    record("commander_synergy", (factors["commander_base"] if commanders else 0) + leaders * factors["commander_combo"],
           f"已解析 {len(commanders)} 名指挥官，参与 {leaders} 条已知组合，每条加 {factors['commander_combo']} 分。")
    record("redundancy", len(winning) * factors["redundant_route"],
           f"{len(winning)} 条直接制胜路线，每条 {factors['redundant_route']} 分。")

    dimensions = []
    for key, spec in config["dimensions"].items():
        score, reason = scores[key]
        weight = float(spec["weight"])
        dimensions.append(ScoreDimension(key, spec["label"], score, weight, round(score * weight, 5), reason))
    weight_total = sum(item.weight for item in dimensions)
    raw = sum(item.score * item.weight for item in dimensions) / weight_total
    final = round(max(1.0, min(10.0, 1 + raw * 0.9)), 1)
    increases = tuple(item.explanation for item in dimensions if item.score >= 7)
    decreases = tuple(item.explanation for item in dimensions if item.score <= 3)
    return PowerScore(final, round(raw, 2), tuple(dimensions), increases, decreases,
                      "Power Level 是项目自定义的确定性启发式估算，适用于 Rule 0 讨论。")
