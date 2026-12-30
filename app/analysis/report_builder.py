"""将已解析的卡牌、牌组证据和评分组装为一份可复用的报告。"""

from typing import Any

from app.analysis.bracket_analyzer import analyze_bracket, load_bracket_config
from app.analysis.classifier import classify_entries, load_tag_config
from app.analysis.combat import analyze_combat, load_combat_config
from app.analysis.combo_detector import detect_combos, load_combo_config
from app.analysis.customization import CustomizationError, apply_customization
from app.analysis.monte_carlo import load_simulation_config, simulate_combo_access
from app.analysis.power_scorer import load_power_config, score_power
from app.analysis.salt_scorer import load_salt_config, score_salt
from app.analysis.statistics import calculate_statistics
from app.analysis.tutors import analyze_tutors, load_tutor_config
from app.analysis.win_turn_estimator import estimate_win_turn, load_win_turn_config
from app.models import ResolvedEntry


def build_report(
    deck: list[ResolvedEntry],
    commanders: list[ResolvedEntry],
    *,
    tag_config: dict[str, Any] | None = None,
    combo_config: dict[str, Any] | None = None,
    win_turn_config: dict[str, Any] | None = None,
    power_config: dict[str, Any] | None = None,
    custom_config_text: str = "",
    tutor_config: dict[str, Any] | None = None,
    combat_config: dict[str, Any] | None = None,
) -> dict[str, object]:
    active_tag_config = tag_config or load_tag_config()
    active_power_config = power_config or load_power_config()
    customization_notes: tuple[str, ...] = ()
    customization_errors: tuple[str, ...] = ()
    try:
        active_tag_config, active_power_config, customization_notes = apply_customization(
            active_tag_config, active_power_config, custom_config_text
        )
    except CustomizationError as exc:
        customization_errors = (str(exc),)
    classifications, tag_counts = classify_entries(commanders + deck, active_tag_config)
    tag_summary = [
        {"key": key, "label": active_tag_config["tags"][key]["label"], "count": count}
        for key, count in tag_counts.items()
    ]
    statistics = calculate_statistics(deck, commanders)
    complete_combos, near_combos = detect_combos(deck, commanders, combo_config or load_combo_config())
    tutors = analyze_tutors(deck, commanders, classifications, complete_combos, tutor_config or load_tutor_config())
    combat = analyze_combat(deck, commanders, combat_config or load_combat_config())
    turn_rules = win_turn_config or load_win_turn_config()
    win_turn = estimate_win_turn(
        complete_combos, tag_counts, statistics, deck, commanders,
        turn_rules, tutors=tutors,
    )
    power = score_power(
        tag_counts, complete_combos, win_turn, statistics, deck, commanders, active_power_config,
        tutors=tutors, combat=combat,
    )
    salt = score_salt(classifications, load_salt_config())
    bracket = analyze_bracket(
        tag_counts, complete_combos, win_turn, deck, commanders, load_bracket_config(),
        tutor_units=tutors.effective, combat_score=combat.score,
    )
    simulation = simulate_combo_access(deck, commanders, complete_combos, load_simulation_config())
    return {
        "commanders": commanders, "deck": deck,
        "statistics": statistics,
        "classifications": classifications, "tag_summary": tag_summary,
        "complete_combos": complete_combos, "near_combos": near_combos,
        "tutors": tutors, "combat": combat,
        "tutor_threshold": turn_rules["thresholds"]["tutors"],
        "dimensions": {d.key: d for d in power.dimensions},
        "weight_total": sum(d.weight for d in power.dimensions),
        "win_turn": win_turn,
        "power": power, "salt": salt, "bracket": bracket,
        "simulation": simulation,
        "customization_notes": customization_notes, "customization_errors": customization_errors,
    }
