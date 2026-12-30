import re
from collections import Counter
from typing import Any

import requests

from app.card_names import normalize_name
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
            if not isinstance(payload, dict):
                raise TypeError
            commanders, mainboard, name = parser(payload)
            if len(commanders) > 2 or len({n.casefold() for n in commanders}) != len(commanders):
                raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
            raise DeckImportError(f"{source} 返回了无法识别的牌表格式。") from exc
        if not commanders:
            raise DeckImportError(f"{source} 牌表中未识别到 Commander。")
        if not mainboard:
            raise DeckImportError(f"{source} 牌表中未识别到主牌。")
        return ImportedDeck(source, source_url, name, "\n".join(commanders), self._format_entries(mainboard))

    @staticmethod
    def _card_name(value: Any) -> str:
        if isinstance(value, str):
            return normalize_name(value)
        if not isinstance(value, dict):
            return ""
        card = value.get("card", value)
        if isinstance(card, dict):
            oracle = card.get("oracleCard") or card.get("oracle_card") or {}
            return normalize_name(oracle.get("name") or card.get("name") or "")
        return ""

    @classmethod
    def _parse_moxfield(cls, payload: dict[str, Any]):
        def board(key):
            entries = payload.get(key)
            if entries is not None:
                return entries
            return (payload.get("boards") or {}).get(key, {}).get("cards", {})

        commanders = cls._mapping_entries(board("commanders"), names_only=True)
        mainboard = cls._mapping_entries(board("mainboard"))
        return commanders, mainboard, str(payload.get("name") or "Moxfield 牌表")

    @classmethod
    def _mapping_entries(cls, mapping: Any, names_only: bool = False):
        result = []
        values = mapping.values() if isinstance(mapping, dict) else mapping if isinstance(mapping, list) else []
        for value in values:
            name = cls._card_name(value)
            quantity = cls._quantity(value)
            if not name or (names_only and quantity != 1):
                raise ValueError
            result.append(name if names_only else (name, quantity))
        return result

    @staticmethod
    def _quantity(value: Any) -> int:
        raw = value.get("quantity", 1) if isinstance(value, dict) else 1
        if not re.fullmatch(r"[1-9][0-9]{0,5}", str(raw)):
            raise ValueError
        return int(raw)

    @classmethod
    def _parse_archidekt(cls, payload: dict[str, Any]):
        commanders: list[str] = []
        mainboard: list[tuple[str, int]] = []
        outside = {"sideboard", "maybeboard", "considering", "companion", "tokens", "token"}
        outside.update(str(c["name"]).strip().casefold() for c in payload.get("categories") or []
                       if isinstance(c, dict) and c.get("includedInDeck") is False)
        for entry in payload.get("cards", []):
            categories = entry.get("categories") or []
            if isinstance(categories, (str, dict)):
                categories = [categories]
            if any(isinstance(item, dict) and item.get("includedInDeck") is False for item in categories):
                continue
            labels = {
                str(item.get("name", "") if isinstance(item, dict) else item).strip().casefold()
                for item in categories
            }
            if labels & outside or entry.get("includedInDeck") is False:
                continue
            name = cls._card_name(entry)
            quantity = cls._quantity(entry)
            if not name:
                raise ValueError
            if "commander" in labels:
                if quantity != 1:
                    raise ValueError
                commanders.append(name)
            else:
                mainboard.append((name, quantity))
        explicit = payload.get("commanders", [])
        if not commanders and explicit:
            commanders = cls._mapping_entries(explicit, names_only=True)
            command_names = {n.casefold() for n in commanders}
            mainboard = [(n, q) for n, q in mainboard if n.casefold() not in command_names]
        return commanders, mainboard, str(payload.get("name") or "Archidekt 牌表")

    @staticmethod
    def _format_entries(entries: list[tuple[str, int]]) -> str:
        counts: Counter[str] = Counter()
        display: dict[str, str] = {}
        for name, quantity in entries:
            key = name.casefold()
            counts[key] += quantity
            display.setdefault(key, name)
        return "\n".join(f"{counts[key]} {display[key]}" for key in sorted(counts, key=lambda item: display[item].casefold()))
