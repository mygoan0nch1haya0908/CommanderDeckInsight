import json
from pathlib import Path
from typing import Any

from app.models import BracketResult, ComboMatch, ResolvedEntry, WinTurnEstimate

DEFAULT_BRACKET_PATH = Path(__file__).parents[1] / "config" / "bracket_rules.json"


def load_bracket_config(path: str | Path = DEFAULT_BRACKET_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def analyze_bracket(tag_counts: dict[str, int], combos: list[ComboMatch], win_turn: WinTurnEstimate,
                    deck: list[ResolvedEntry], commanders: list[ResolvedEntry], config: dict[str, Any],
                    *, tutor_units: float = 0, combat_score: float = 0) -> BracketResult:
    triggers: list[str] = []
    bracket = 1
    thresholds = config["thresholds"]
    if tutor_units or tag_counts.get("fast_mana", 0) or tag_counts.get("extra_turns", 0):
        bracket = 2
        triggers.append(f"导师折算 {tutor_units:.2f} 张，快速法术力 {tag_counts.get('fast_mana', 0)} 张，"
                        f"额外回合 {tag_counts.get('extra_turns', 0)} 张。")
    if any(item.category == "synergy" for item in combos):
        bracket = 3
        triggers.append("检测到完整强协同。")
    if tutor_units >= thresholds["bracket3_tutors"]:
        bracket = 3
        triggers.append(f"导师折算达到 {thresholds['bracket3_tutors']} 张。")
    for level in (3, 2):
        limit = thresholds[f"bracket{level}_combat"]
        if combat_score >= limit:
            bracket = max(bracket, level)
            triggers.append(f"战斗伤害 {combat_score:g}/10 达到第 {level} 档阈值 {limit:g}。")
            break
    if any(item.is_win_route for item in combos) or tag_counts.get("fast_mana", 0) >= thresholds["bracket4_fast_mana"]:
        bracket = 4
        triggers.append("检测到直接制胜路线或高密度快速法术力。")
    if win_turn.available and win_turn.expected_range[0] <= thresholds["bracket5_win_turn"]:
        bracket = 5
        triggers.append("Goldfish 典型制胜范围达到项目最高档速度阈值。")
    names = {item.card.name for item in deck + commanders}
    game_changers = tuple(sorted(names & set(config["highlight_cards"])))
    if game_changers:
        bracket = max(bracket, int(config["highlight_minimum_bracket"]))
        triggers.append("包含项目重点牌清单中的牌。")
    uncertainty = ["本项目规则不是官方 Commander Bracket 裁决。"]
    if not win_turn.available:
        uncertainty.append("缺少可靠 Expected Win Turn，Bracket 置信度降低。")
    label = config["labels"][str(bracket)]
    return BracketResult(bracket, label, tuple(dict.fromkeys(triggers)), game_changers, tuple(uncertainty),
                         "Bracket 为可更新的项目规则估算，不代表 Wizards of the Coast 或 Commander Rules Committee 的官方裁定。")
