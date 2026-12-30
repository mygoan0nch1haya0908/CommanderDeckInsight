import math
import unicodedata
from typing import Any

import requests

from app.card_names import normalize_name
from app.integrations.cache import JsonCache
from app.models import CardData


class ScryfallError(Exception):
    def __init__(self, message: str, *, resolved: dict[str, CardData] | None = None,
                 not_found: list[str] | None = None) -> None:
        super().__init__(message)
        self.resolved = resolved or {}
        self.not_found = not_found or []


class CardNotFoundError(ScryfallError):
    pass


class ScryfallClient:
    API_URL = "https://api.scryfall.com/cards/named"
    COLLECTION_URL = "https://api.scryfall.com/cards/collection"
    COLLECTION_LIMIT = 75

    def __init__(self, cache: JsonCache, user_agent: str, timeout: float = 10.0) -> None:
        self.cache, self.user_agent, self.timeout = cache, user_agent, timeout

    def get_card(self, name: str) -> CardData:
        cached = self._cached(name)
        if cached is not None:
            return cached[1]
        try:
            response = requests.get(self.API_URL, params={"exact": name}, headers={"User-Agent": self.user_agent, "Accept": "application/json"}, timeout=self.timeout)
        except requests.RequestException as exc:
            raise ScryfallError("暂时无法连接卡牌数据服务，请稍后重试。") from exc
        if response.status_code == 404:
            raise CardNotFoundError(f"Scryfall 未找到卡牌：{name}")
        try:
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise ScryfallError("卡牌数据服务返回了无效响应，请稍后重试。") from exc
        card = _validated_card(payload)
        if not card or not _matches_payload(name, payload):
            raise ScryfallError("卡牌数据格式无效或卡名不匹配。")
        self._store(name, payload)
        return card

    def _store(self, name: str, payload: dict[str, Any]) -> None:
        try:
            self.cache.set(name, payload)
        except OSError:
            # 缓存不可写不应让已成功的查牌变成服务故障。
            pass

    def get_cards(self, names: list[str]) -> list[CardData]:
        """批量获取全部卡牌；任一卡名不存在时保持原有异常语义。"""
        cards, not_found = self.resolve_cards(names)
        if not_found:
            raise CardNotFoundError(f"Scryfall 未找到候选地：{', '.join(not_found)}")
        try:
            return [cards[name.casefold()] for name in names]
        except KeyError as exc:
            raise ScryfallError("候选地批量响应不完整。") from exc

    def _cached(self, name: str) -> tuple[dict[str, Any], CardData] | None:
        payload = self.cache.get(name)
        card = _validated_card(payload)
        if card and _matches_payload(name, payload):
            return payload, card
        return None

    def _collection(self, names: list[str]) -> dict[str, Any]:
        try:
            response = requests.post(
                self.COLLECTION_URL, json={"identifiers": [{"name": name} for name in names]},
                headers={"User-Agent": self.user_agent, "Accept": "application/json;q=0.9,*/*;q=0.8"},
                timeout=self.timeout,
            )
            if response.status_code == 429:
                raise ScryfallError("卡牌数据服务请求过于频繁，请稍候一分钟后重试。")
            response.raise_for_status()
            result = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise ScryfallError("卡牌批量查询失败，请稍后重试。") from exc
        if not isinstance(result, dict) or not isinstance(result.get("data"), list) or not isinstance(result.get("not_found", []), list):
            raise ScryfallError("卡牌数据服务返回了无效的批量响应。")
        return result

    def resolve_cards(self, names: list[str]) -> tuple[dict[str, CardData], list[str]]:
        """按牌面合并请求。整张牌名须匹配，不能只凭正面相同接受错误背面。"""
        display = {name.casefold(): name for name in names}
        resolved: dict[str, CardData] = {}
        requests_by_key: dict[str, str] = {}
        index: dict[str, dict[str, tuple[dict, CardData]]] = {}

        def remember(payload: dict, card: CardData) -> None:
            for alias in payload_name_keys(payload):
                index.setdefault(_match_key(alias), {})[card.name] = (payload, card)

        def candidates(name: str, exact_only: bool = False):
            options = index.get(_match_key(name), {})
            if exact_only or len(options) > 1:
                key = normalize_name(name).casefold()
                return {k: v for k, v in options.items() if key in payload_name_keys(v[0])}
            return options

        for key, name in display.items():
            cached = self._cached(name)
            if cached:
                remember(*cached)
                resolved[key] = cached[1]
        for key, name in display.items():
            if key in resolved:
                continue
            lookup = collection_lookup_name(name)
            if lookup.casefold() != key and not candidates(lookup, exact_only=True):
                cached = self._cached(lookup)
                if cached:
                    remember(*cached)
            known = candidates(name, exact_only=True)
            if len(known) == 1:
                resolved[key] = next(iter(known.values()))[1]
            else:
                requests_by_key.setdefault(lookup.casefold(), lookup)

        pending = list(requests_by_key.values())
        failed = set()
        problem = ""
        for offset in range(0, len(pending), self.COLLECTION_LIMIT):
            try:
                response = self._collection(pending[offset:offset + self.COLLECTION_LIMIT])
            except ScryfallError as exc:
                problem = str(exc)
                break
            for item in response.get("not_found", []):
                if isinstance(item, dict):
                    failed.add(str(item.get("name", "")).casefold())
            for payload in response["data"]:
                card = _validated_card(payload)
                if not card:
                    problem = "卡牌数据服务返回了无法解析的卡牌。"
                    continue
                remember(payload, card)
                self._store(card.name, payload)

        not_found, incomplete = [], []
        for key, name in display.items():
            if key in resolved:
                continue
            lookup = collection_lookup_name(name)
            rejected = lookup.casefold() in failed
            matches = candidates(name, exact_only=rejected or bool(problem))
            if len(matches) == 1:
                payload, resolved[key] = next(iter(matches.values()))
                if key != resolved[key].name.casefold():
                    self._store(name, payload)
            elif rejected or matches or (" // " in normalize_name(name) and candidates(lookup)):
                not_found.append(name)
            else:
                incomplete.append(name)
        if problem or incomplete:
            message = problem or "卡牌数据服务批量响应不完整。"
            if incomplete:
                message += " 未完成查询的卡牌包括 " + "、".join(incomplete) + "。"
            raise ScryfallError(message, resolved=resolved, not_found=not_found)
        return resolved, not_found


def collection_lookup_name(name: str) -> str:
    return normalize_name(name).split(" // ", 1)[0].strip()


def _match_key(name: str) -> str:
    # 宽松键只核对已经返回的候选，不用模糊相似度自动换牌。
    text = unicodedata.normalize("NFKD", normalize_name(name).casefold().replace("æ", "ae"))
    return "".join(c for c in text if not unicodedata.combining(c) and c not in "',. -")


def payload_name_keys(payload: dict[str, Any]) -> set[str]:
    keys = set()
    for source in [payload, *(payload.get("card_faces") or ())]:
        for field in ("name", "printed_name", "flavor_name"):
            name = source.get(field)
            if isinstance(name, str) and name.strip():
                keys.add(normalize_name(name).casefold())
    return keys


def _matches_payload(name: str, payload: dict[str, Any]) -> bool:
    return any(_match_key(name) == _match_key(alias) for alias in payload_name_keys(payload))


def _validated_card(payload: Any) -> CardData | None:
    if not isinstance(payload, dict) or not isinstance(payload.get("name"), str) or not payload["name"].strip():
        return None
    faces = payload.get("card_faces") or []
    if not isinstance(faces, list) or not all(isinstance(face, dict) for face in faces):
        return None
    for source in [payload, *faces]:
        for field in ("color_identity", "keywords", "colors", "produced_mana"):
            values = source.get(field) or []
            if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
                return None
        for field in ("name", "type_line", "mana_cost", "oracle_text"):
            if source.get(field) is not None and not isinstance(source[field], str):
                return None
        power = source.get("power")
        if power is not None and (not isinstance(power, (str, int)) or len(str(power)) > 100):
            return None
    if any(color not in {"W", "U", "B", "R", "G"} for color in payload.get("color_identity") or []):
        return None
    for field in ("legalities", "prices"):
        entries = payload.get(field) or {}
        if not isinstance(entries, dict) or any(value is not None and not isinstance(value, str) for value in entries.values()):
            return None
    try:
        card = card_from_payload(payload)
        if math.isfinite(card.mana_value) and card.mana_value >= 0:
            return card
    except (KeyError, AttributeError, ValueError, TypeError, OverflowError):
        pass
    return None


def card_from_payload(payload: dict[str, Any]) -> CardData:
    faces = tuple(payload.get("card_faces") or ())
    front = faces[0] if faces else payload
    image_uri = (payload.get("image_uris") or {}).get("normal")
    if not image_uri:
        image_uri = next(((face.get("image_uris") or {}).get("normal") for face in faces if (face.get("image_uris") or {}).get("normal")), None)
    return CardData(
        name=str(payload.get("name", "Unknown")), mana_value=float(payload.get("cmc", 0)),
        color_identity=tuple(payload.get("color_identity") or ()), type_line=str(payload.get("type_line") or " // ".join(f.get("type_line", "") for f in faces)),
        power=front.get("power"), colors=tuple(front.get("colors") or ()),
        keywords=tuple(front.get("keywords") or ()),
        oracle_text=str(payload.get("oracle_text") or "\n".join(str(f.get("oracle_text", "")) for f in faces)),
        mana_cost=str(payload.get("mana_cost") or " // ".join(str(f.get("mana_cost", "")) for f in faces)),
        legalities=dict(payload.get("legalities") or {}), image_uri=image_uri, card_faces=faces,
        produced_mana=tuple(payload.get("produced_mana") or ()),
        prices=dict(payload.get("prices") or {}), reserved=bool(payload.get("reserved", False)),
    )
