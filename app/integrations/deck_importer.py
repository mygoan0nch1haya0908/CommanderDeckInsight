import re
from collections import Counter
from typing import Any

import requests

from app.models import ImportedDeck


class DeckImportError(Exception):
    """第三方牌表无法安全导入。"""


class ThirdPartyDeckImporter:
    """隔离第三方未承诺稳定的只读牌表接口。"""

    MOXFIELD = re.compile(r"^https?://(?:www\.)?moxfield\.com/decks/([A-Za-z0-9_-]+)(?:[/?#].*)?$", re.I)
    ARCHIDEKT = re.compile(r"^https?://(?:www\.)?archidekt\.com/decks/(\d+)(?:[/?#].*)?$", re.I)

    def __init__(self, session=None, timeout: float = 10, user_agent: str = "CommanderDeckInsight/0.1"):
        self.session = session or requests.Session()
        self.timeout = timeout
        self.headers = {"User-Agent": user_agent, "Accept": "application/json"}

    def import_url(self, url: str) -> ImportedDeck:
        value = url.strip()
        match = self.MOXFIELD.match(value)
        if match:
            endpoint = f"https://api2.moxfield.com/v2/decks/all/{match.group(1)}"
            return self._fetch(value, endpoint, "Moxfield", self._parse_moxfield)
        match = self.ARCHIDEKT.match(value)
        if match:
            endpoint = f"https://archidekt.com/api/decks/{match.group(1)}/"
            return self._fetch(value, endpoint, "Archidekt", self._parse_archidekt)
        raise DeckImportError("仅支持公开的 Moxfield 或 Archidekt 牌表 URL。")

    def _fetch(self, source_url: str, endpoint: str, source: str, parser) -> ImportedDeck:
        try:
            response = self.session.get(endpoint, headers=self.headers, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise DeckImportError(f"{source} 牌表读取失败：{exc}") from exc
        try:
            commanders, mainboard, name = parser(payload)
        except (KeyError, TypeError, ValueError) as exc:
            raise DeckImportError(f"{source} 返回了无法识别的牌表格式。") from exc
        if not commanders:
            raise DeckImportError(f"{source} 牌表中未识别到 Commander。")
        if not mainboard:
            raise DeckImportError(f"{source} 牌表中未识别到主牌。")
        return ImportedDeck(source, source_url, name, "\n".join(commanders), self._format_entries(mainboard))

    @staticmethod
    def _card_name(value: Any) -> str:
        if isinstance(value, str):
            return value.strip()
        if not isinstance(value, dict):
            return ""
        card = value.get("card", value)
        if isinstance(card, dict):
            oracle = card.get("oracleCard") or card.get("oracle_card") or {}
            return str(card.get("name") or oracle.get("name") or "").strip()
        return ""

    @classmethod
    def _parse_moxfield(cls, payload: dict[str, Any]):
        commanders = cls._mapping_entries(payload.get("commanders", {}), names_only=True)
        mainboard = cls._mapping_entries(payload.get("mainboard", {}))
        sideboard = cls._mapping_entries(payload.get("companions", {}), names_only=True)
        commanders.extend(name for name in sideboard if name not in commanders)
        return commanders[:2], mainboard, str(payload.get("name") or "Moxfield 牌表")

    @classmethod
    def _mapping_entries(cls, mapping: Any, names_only: bool = False):
        result = []
        values = mapping.values() if isinstance(mapping, dict) else mapping if isinstance(mapping, list) else []
        for value in values:
            name = cls._card_name(value)
            if not name:
                continue
            if names_only:
                result.append(name)
            else:
                quantity = int(value.get("quantity", 1)) if isinstance(value, dict) else 1
                result.append((name, quantity))
        return result

    @classmethod
    def _parse_archidekt(cls, payload: dict[str, Any]):
        commanders: list[str] = []
        mainboard: list[tuple[str, int]] = []
        for entry in payload.get("cards", []):
            name = cls._card_name(entry)
            if not name:
                continue
            categories = entry.get("categories", [])
            labels = {
                str(item.get("name", "") if isinstance(item, dict) else item).casefold()
                for item in categories
            }
            quantity = int(entry.get("quantity", 1))
            if "commander" in labels:
                commanders.extend([name] * min(quantity, 2))
            else:
                mainboard.append((name, quantity))
        explicit = payload.get("commanders", [])
        if not commanders and explicit:
            commanders = cls._mapping_entries(explicit, names_only=True)
        return commanders[:2], mainboard, str(payload.get("name") or "Archidekt 牌表")

    @staticmethod
    def _format_entries(entries: list[tuple[str, int]]) -> str:
        counts: Counter[str] = Counter()
        display: dict[str, str] = {}
        for name, quantity in entries:
            key = name.casefold()
            counts[key] += quantity
            display.setdefault(key, name)
        return "\n".join(f"{counts[key]} {display[key]}" for key in sorted(counts, key=lambda item: display[item].casefold()))
