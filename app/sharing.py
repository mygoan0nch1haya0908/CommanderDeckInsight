from itsdangerous import BadData, URLSafeTimedSerializer


class ShareTokenError(ValueError):
    pass


def create_share_token(secret_key: str, commander_text: str, deck_text: str) -> str:
    serializer = URLSafeTimedSerializer(secret_key, salt="deck-share-v1")
    return serializer.dumps({"commanders": commander_text, "decklist": deck_text})


def read_share_token(secret_key: str, token: str, max_age: int = 2_592_000) -> tuple[str, str]:
    serializer = URLSafeTimedSerializer(secret_key, salt="deck-share-v1")
    try:
        payload = serializer.loads(token, max_age=max_age)
        commanders = payload["commanders"]
        decklist = payload["decklist"]
        if not isinstance(commanders, str) or not isinstance(decklist, str):
            raise TypeError
        return commanders, decklist
    except (BadData, KeyError, TypeError) as exc:
        raise ShareTokenError("分享链接无效或已经过期。") from exc
