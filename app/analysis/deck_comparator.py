from app.models import DeckComparison


def compare_reports(left: dict, right: dict, left_name: str = "牌组 A", right_name: str = "牌组 B") -> DeckComparison:
    """只比较已经完成的确定性分析结果。"""
    ls, rs = left["statistics"], right["statistics"]

    def win_range(report):
        estimate = report["win_turn"]
        return f"{estimate.expected_range[0]}–{estimate.expected_range[1]}" if estimate.available else "无法可靠估算"

    def combat_turns(report):
        return " / ".join(f"第 {p.turn} 回合 {p.damage:g} 点" for p in report["combat"].checkpoints)

    def commander_clocks(report):
        return "、".join(f"{c.name} {c.attacks} 次" for c in report["combat"].commanders) or "无法估算"

    metrics = (
        ("总张数", str(ls["total_cards"]), str(rs["total_cards"])),
        ("土地", str(ls["land_count"]), str(rs["land_count"])),
        ("平均法术力值", str(ls["average_mana_value"]), str(rs["average_mana_value"])),
        ("Power Level", str(left["power"].final_score), str(right["power"].final_score)),
        ("导师强度 / 10", str(left["dimensions"]["tutors"].score), str(right["dimensions"]["tutors"].score)),
        ("折算导师张数", f"{left['tutors'].effective:.2f}", f"{right['tutors'].effective:.2f}"),
        ("战斗伤害 / 10", str(left["combat"].score), str(right["combat"].score)),
        ("对单人累计伤害", combat_turns(left), combat_turns(right)),
        ("指挥官独立击倒所需攻击", commander_clocks(left), commander_clocks(right)),
        ("Saltiness", str(left["salt"].score), str(right["salt"].score)),
        ("Bracket", str(left["bracket"].bracket), str(right["bracket"].bracket)),
        ("Goldfish 回合", win_range(left), win_range(right)),
    )
    left_tags = {item["label"]: item["count"] for item in left["tag_summary"]}
    right_tags = {item["label"]: item["count"] for item in right["tag_summary"]}
    tags = tuple((label, left_tags.get(label, 0), right_tags.get(label, 0)) for label in sorted(left_tags.keys() | right_tags.keys()))
    summary = []
    delta = left["power"].final_score - right["power"].final_score
    if abs(delta) >= 0.5:
        stronger = left_name if delta > 0 else right_name
        summary.append(f"{stronger} 的启发式 Power Level 更高。")
    else:
        summary.append("两副牌的启发式 Power Level 接近。")
    if left["combat"].missing_slots or right["combat"].missing_slots or not (left["is_complete"] and right["is_complete"]):
        summary.append("部分牌表有缺失，未解析的牌不贡献战斗伤害或导师目标，请补全后比较。")
    if left["salt"].score != right["salt"].score:
        saltier = left_name if left["salt"].score > right["salt"].score else right_name
        summary.append(f"{saltier} 的规则内 Saltiness 更高。")
    return DeckComparison(left_name, right_name, metrics, tags, tuple(summary))
