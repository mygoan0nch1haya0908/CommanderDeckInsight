import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from app.analysis.tutors import search_clauses
from app.models import CardClassification, CardData, CardTag, ResolvedEntry, TagEvidence

DEFAULT_CONFIG_PATH = Path(__file__).parents[1] / "config" / "card_tags.json"
CONFIDENCE_ORDER = {"low": 0, "medium": 1, "high": 2}


def load_tag_config(path: str | Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """读取集中式标签规则配置。"""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def classify_card(card: CardData, config: dict[str, Any]) -> tuple[CardTag, ...]:
    """用可解释规则和策划名单为单张牌添加标签。"""
    matches: dict[str, list[TagEvidence]] = {}
    fields = {
        "oracle_text": card.oracle_text,
        "type_line": card.type_line,
        "mana_cost": card.mana_cost,
        "all_text": "\n".join((card.type_line, card.oracle_text, card.mana_cost)),
    }

    for tag_key, tag_config in config["tags"].items():
        for rule in tag_config.get("rules", []):
            value = fields.get(rule.get("field", "oracle_text"), "")
            if not re.search(rule["pattern"], value, re.IGNORECASE):
                continue
            if any(re.search(pattern, card.type_line, re.IGNORECASE) for pattern in rule.get("exclude_type_patterns", [])):
                continue
            if any(re.search(pattern, value, re.IGNORECASE) for pattern in rule.get("exclude_patterns", [])):
                continue
            if rule.get("nonland_search") and not search_clauses(card.oracle_text):
                continue
            matches.setdefault(tag_key, []).append(
                TagEvidence(rule["reason"], f"rule:{rule['id']}", rule.get("confidence", "medium"))
            )

    curated = config.get("curated_cards", {}).get(card.name.casefold(), {})
    for tag_key in curated.get("remove", []):
        matches.pop(tag_key, None)
    for override in curated.get("add", []):
        matches.setdefault(override["tag"], []).append(
            TagEvidence(override["reason"], "curated", override.get("confidence", "high"))
        )

    results: list[CardTag] = []
    for tag_key in config["tags"]:
        evidence = matches.get(tag_key)
        if not evidence:
            continue
        confidence = max((item.confidence for item in evidence), key=lambda item: CONFIDENCE_ORDER.get(item, 0))
        results.append(CardTag(tag_key, config["tags"][tag_key]["label"], tuple(evidence), confidence))
    return tuple(results)


def classify_entries(entries: list[ResolvedEntry], config: dict[str, Any]) -> tuple[list[CardClassification], dict[str, int]]:
    """分类整副牌，并按实际张数统计每种标签。"""
    classifications: list[CardClassification] = []
    counts: Counter[str] = Counter()
    for item in entries:
        tags = classify_card(item.card, config)
        if not tags:
            continue
        classifications.append(CardClassification(item.card.name, item.entry.quantity, tags))
        for tag in tags:
            counts[tag.key] += item.entry.quantity
    ordered_counts = {key: counts[key] for key in config["tags"] if counts[key]}
    return classifications, ordered_counts
