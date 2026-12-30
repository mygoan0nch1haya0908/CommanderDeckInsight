import json
from pathlib import Path
from typing import Any

from app.analysis.tutors import TutorAnalysis
from app.models import ComboMatch, ResolvedEntry, WinTurnAdjustment, WinTurnEstimate

DEFAULT_WEIGHTS_PATH = Path(__file__).parents[1] / "config" / "win_turn_weights.json"


def load_win_turn_config(path: str | Path = DEFAULT_WEIGHTS_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def estimate_win_turn(
    combos: list[ComboMatch],
    tag_counts: dict[str, int],
    statistics: dict[str, object],
    deck: list[ResolvedEntry],
    commanders: list[ResolvedEntry],
    config: dict[str, Any],
    *, tutors: TutorAnalysis | None = None,
) -> WinTurnEstimate:
    """透明、确定性的无干扰 Goldfish 回合范围估算。"""
    routes = [combo for combo in combos if combo.is_win_route]
    if not routes:
        return WinTurnEstimate(
            False, None, None, None, "unknown", "low", None, (), (), (),
            "无法可靠估算预期制胜回合：本地规则库未发现可靠制胜路线。这不代表牌组无法获胜。",
        )

    estimates = []
    for route in routes:
        access = tutors.for_route(route.combo_id) if tutors else None
        estimates.append(_estimate_route(
            route, len(routes), access.effective if access else 0, tag_counts,
            statistics, deck, commanders, config,
        ))
    return min(estimates, key=lambda e: (e.expected_range, e.fastest_turn, e.primary_route))


def _estimate_route(
    route: ComboMatch, winning_routes: int, tutor_units: float, tag_counts: dict[str, int],
    statistics: dict[str, object], deck: list[ResolvedEntry], commanders: list[ResolvedEntry],
    config: dict[str, Any],
) -> WinTurnEstimate:
    fastest = route.earliest_turn
    base_turn = int(config["base_turn"])
    changes: list[WinTurnAdjustment] = []

    def adjust(key: str, turns: int, reason: str) -> None:
        if turns:
            changes.append(WinTurnAdjustment(key, turns, reason))

    component_count = len(route.required_cards)
    if component_count <= 2 and route.total_mana <= config["thresholds"]["low_mana_combo"]:
        adjust("low_mana_combo", config["adjustments"]["low_mana_two_card"], "低费用的两张以内制胜组合提高速度。")
    if component_count >= 3:
        adjust("many_components", config["adjustments"]["three_plus_cards"], "制胜路线需要三张或更多组件。")
    if route.total_mana >= config["thresholds"]["high_total_mana"]:
        adjust("high_total_mana", config["adjustments"]["high_total_mana"], "制胜路线总费用较高。")
    if len(route.colors) >= config["thresholds"]["three_plus_colors"]:
        adjust("strict_colors", config["adjustments"]["three_plus_colors"], "制胜路线颜色要求较多。")

    required = {name.casefold() for name in route.required_cards}
    commander_mv = max((item.card.mana_value for item in commanders if item.card.name.casefold() in required), default=0)
    if route.commander_participates:
        adjust("commander_access", config["adjustments"]["commander_component"], "Commander 位于命令区，关键组件可稳定获得。")
        if commander_mv >= config["thresholds"]["high_commander_mv"]:
            adjust("expensive_commander", config["adjustments"]["high_commander_mv"], "参与路线的 Commander 费用较高。")

    for tag, threshold_key, adjustment_key, reason in (
        ("fast_mana", "fast_mana", "fast_mana", "快速法术力提高理论展开速度。"),
        ("ramp", "ramp", "ramp", "法术力加速数量充足。"),
        ("card_draw", "card_draw", "card_draw", "抓牌提高找到制胜路线的速度。"),
        ("card_selection", "card_selection", "card_selection", "牌张筛选提高路线一致性。"),
        ("protection", "protection", "protection", "保护手段有助于稳定执行制胜路线。"),
    ):
        if tag_counts.get(tag, 0) >= config["thresholds"][threshold_key]:
            adjust(tag, config["adjustments"][adjustment_key], reason)

    if tutor_units >= config["thresholds"]["tutors"]:
        adjust("tutor", config["adjustments"]["tutors"], f"能获取本路线组件的导师折算为 {tutor_units:.2f} 张。")
    if winning_routes >= config["thresholds"]["redundant_routes"]:
        adjust("redundancy", config["adjustments"]["redundant_routes"], "检测到多条可靠制胜路线。")

    average_mv = float(statistics.get("average_mana_value", 0))
    land_count = int(statistics.get("land_count", 0))
    if average_mv >= config["thresholds"]["high_average_mv"]:
        adjust("high_curve", config["adjustments"]["high_average_mv"], "非地牌平均法术力值较高。")
    if land_count < config["thresholds"]["low_land_count"]:
        adjust("low_lands", config["adjustments"]["low_land_count"], "土地数量偏低，可能影响稳定展开。")

    lands = [item for item in deck if "Land" in item.card.front_type]
    tapped = sum(item.entry.quantity for item in lands if "enters tapped" in item.card.front_text.casefold())
    total_lands = sum(item.entry.quantity for item in lands)
    if total_lands and tapped / total_lands >= config["thresholds"]["tapped_land_ratio"]:
        adjust("tapped_lands", config["adjustments"]["tapped_land_ratio"], "进场横置地比例较高。")
    if len(route.prerequisites) >= config["thresholds"]["many_prerequisites"]:
        adjust("prerequisites", config["adjustments"]["many_prerequisites"], "制胜路线包含多项前置要求。")

    center = max(fastest, base_turn + sum(change.turns for change in changes))
    spread = int(config["range_spread"])
    expected_range = (max(fastest, center - spread), max(fastest, center + spread))
    support = tutor_units + tag_counts.get("card_draw", 0) + tag_counts.get("card_selection", 0)
    consistency = "high" if support >= config["confidence"]["high_support"] or winning_routes >= 3 else "medium" if support >= config["confidence"]["medium_support"] or winning_routes >= 2 else "low"
    levels = {"low": 0, "medium": 1, "high": 2}
    confidence = min(consistency, route.confidence if route.confidence in levels else "low", key=levels.get)
    accelerators = tuple(change.reason for change in changes if change.turns < 0)
    delays = tuple(change.reason for change in changes if change.turns > 0)
    return WinTurnEstimate(
        True, fastest, expected_range, route.name, consistency, confidence, base_turn,
        tuple(changes), accelerators, delays,
        "这是无对手干扰的 Goldfish 启发式估算，不是实际对局保证。",
    )
