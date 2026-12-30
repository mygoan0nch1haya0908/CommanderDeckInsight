from typing import Any

import requests

from app.integrations.cache import JsonCache
from app.models import CardData


class ScryfallError(Exception):
    pass


class CardNotFoundError(ScryfallError):
    pass


class ScryfallClient:
    API_URL = "https://api.scryfall.com/cards/named"
    COLLECTION_URL = "https://api.scryfall.com/cards/collection"
    COLLECTION_LIMIT = 75

    def __init__(self, cache: JsonCache, user_agent: str, timeout: float = 10.0) -> None:
        self.cache, self.user_agent, self.timeout = cache, user_agent, timeout

    def get_card(self, name: str) -> CardData:
        cached = self.cache.get(name)
        if cached is not None:
            return card_from_payload(cached)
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
        if not isinstance(payload, dict):
            raise ScryfallError("卡牌数据格式无效。")
        self.cache.set(name, payload)
        return card_from_payload(payload)

    def get_cards(self, names: list[str]) -> list[CardData]:
        """批量获取全部卡牌；任一卡名不存在时保持原有异常语义。"""
        cards, not_found = self.resolve_cards(names)
        if not_found:
            raise CardNotFoundError(f"Scryfall 未找到候选地：{', '.join(not_found)}")
        try:
            return [cards[name.casefold()] for name in names]
        except KeyError as exc:
            raise ScryfallError("候选地批量响应不完整。") from exc

    def resolve_cards(self, names: list[str]) -> tuple[dict[str, CardData], list[str]]:
        """通过 Collection 分批解析整副牌，并分别返回成功项与未找到项。"""
        payloads: dict[str, dict[str, Any]] = {}
        missing_aliases: dict[str, dict[str, Any]] = {}
        unique_names = list(dict.fromkeys(name.casefold() for name in names))
        display_names = {name.casefold(): name for name in names}
        for key in unique_names:
            name = display_names[key]
            cached = self.cache.get(name)
            if cached is None:
                lookup_name = collection_lookup_name(name)
                item = missing_aliases.setdefault(
                    lookup_name.casefold(), {"name": lookup_name, "aliases": []}
                )
                item["aliases"].append(name)
            else:
                payloads[key] = cached
        not_found: list[str] = []
        lookup_keys = list(missing_aliases)
        for offset in range(0, len(lookup_keys), self.COLLECTION_LIMIT):
            batch_keys = lookup_keys[offset:offset + self.COLLECTION_LIMIT]
            try:
                response = requests.post(
                    self.COLLECTION_URL,
                    json={"identifiers": [{"name": missing_aliases[key]["name"]} for key in batch_keys]},
                    headers={"User-Agent": self.user_agent, "Accept": "application/json;q=0.9,*/*;q=0.8"},
                    timeout=self.timeout,
                )
                if response.status_code == 429:
                    raise ScryfallError("卡牌数据服务请求过于频繁，请稍候一分钟后重试。")
                response.raise_for_status()
                collection = response.json()
            except (requests.RequestException, ValueError) as exc:
                raise ScryfallError("候选地批量查询失败，请稍后重试。") from exc
            if not isinstance(collection, dict):
                raise ScryfallError("卡牌数据服务返回了无效的批量响应。")
            failed_keys = {str(item.get("name", "")).casefold() for item in collection.get("not_found", [])}
            for key in batch_keys:
                if key in failed_keys:
                    not_found.extend(missing_aliases[key]["aliases"])
            for payload in collection.get("data", []):
                canonical_name = str(payload["name"])
                match_keys = payload_name_keys(payload)
                for key in batch_keys:
                    if key not in match_keys:
                        continue
                    for alias in missing_aliases[key]["aliases"]:
                        payloads[alias.casefold()] = payload
                        self.cache.set(alias, payload)
                self.cache.set(canonical_name, payload)
        unresolved_keys = {name.casefold() for name in not_found}
        incomplete = [display_names[key] for key in unique_names if key not in payloads and key not in unresolved_keys]
        if incomplete:
            raise ScryfallError(f"卡牌数据服务批量响应不完整：{', '.join(incomplete)}")
        return {key: card_from_payload(payload) for key, payload in payloads.items()}, not_found


def collection_lookup_name(name: str) -> str:
    """Collection 对双面牌使用正面名称作为稳定查询键。"""
    return name.split(" // ", 1)[0].strip()


def payload_name_keys(payload: dict[str, Any]) -> set[str]:
    """返回规范全名及所有牌面的可匹配名称。"""
    keys = {str(payload.get("name", "")).casefold()}
    keys.update(str(face.get("name", "")).casefold() for face in payload.get("card_faces") or ())
    keys.discard("")
    return keys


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
