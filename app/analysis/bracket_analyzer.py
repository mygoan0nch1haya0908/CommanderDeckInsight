import json
from pathlib import Path
from typing import Any

from app.models import BracketResult, ComboMatch, ResolvedEntry, WinTurnEstimate

DEFAULT_BRACKET_PATH = Path(__file__).parents[1] / "config" / "bracket_rules.json"


def load_bracket_config(path: str | Path = DEFAULT_BRACKET_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def analyze_bracket(tag_counts: dict[str, int], combos: list[ComboMatch], win_turn: WinTurnEstimate,
                    deck: list[ResolvedEntry], commanders: list[ResolvedEntry], config: dict[str, Any]) -> BracketResult:
    triggers: list[str] = []
    bracket = 1
    if tag_counts.get("tutor", 0) or tag_counts.get("fast_mana", 0) or tag_counts.get("extra_turns", 0):
        bracket = 2
    if any(item.category == "synergy" for item in combos) or tag_counts.get("tutor", 0) >= config["thresholds"]["bracket3_tutors"]:
        bracket = max(bracket, 3); triggers.append("存在强协同或较高导师密度。")
    if any(item.wins_directly for item in combos) or tag_counts.get("fast_mana", 0) >= config["thresholds"]["bracket4_fast_mana"]:
        bracket = max(bracket, 4); triggers.append("检测到直接制胜路线或高密度快速法术力。")
    if win_turn.available and win_turn.expected_range[0] <= config["thresholds"]["bracket5_win_turn"]:
        bracket = 5; triggers.append("Goldfish 典型制胜范围达到项目最高档速度阈值。")
    names = {item.card.name for item in deck + commanders}
    game_changers = tuple(sorted(names & set(config["highlight_cards"])))
    if game_changers:
        bracket = max(bracket, int(config["highlight_minimum_bracket"])); triggers.append("包含项目重点牌清单中的牌。")
    uncertainty = ["本项目规则不是官方 Commander Bracket 裁决。"]
    if not win_turn.available:
        uncertainty.append("缺少可靠 Expected Win Turn，Bracket 置信度降低。")
    label = config["labels"][str(bracket)]
    return BracketResult(bracket, label, tuple(dict.fromkeys(triggers)), game_changers, tuple(uncertainty),
                         "Bracket 为可更新的项目规则估算，不代表 Wizards of the Coast 或 Commander Rules Committee 的官方裁定。")
