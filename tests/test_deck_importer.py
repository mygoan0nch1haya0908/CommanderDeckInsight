import pytest
import requests

from app.integrations.deck_importer import DeckImportError, ThirdPartyDeckImporter


class Response:
    def __init__(self, payload, error=None):
        self.payload = payload
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.payload


class Session:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


def test_imports_moxfield_payload_without_network():
    payload = {
        "name": "Krenko Test",
        "commanders": {"krenko": {"quantity": 1, "card": {"name": "Krenko, Mob Boss"}}},
        "mainboard": {
            "ring": {"quantity": 1, "card": {"name": "Sol Ring"}},
            "mountain": {"quantity": 97, "card": {"name": "Mountain"}},
        },
    }
    session = Session(Response(payload))
    result = ThirdPartyDeckImporter(session).import_url("https://www.moxfield.com/decks/abc_DEF-12")
    assert result.source == "Moxfield"
    assert result.commander_text == "Krenko, Mob Boss"
    assert result.deck_text == "97 Mountain\n1 Sol Ring"
    assert session.calls[0][0].endswith("/abc_DEF-12")


def test_imports_archidekt_payload_without_network():
    payload = {"name": "Partner Test", "cards": [
        {"quantity": 1, "card": {"oracleCard": {"name": "Commander One"}}, "categories": ["Commander"]},
        {"quantity": 1, "card": {"name": "Commander Two"}, "categories": [{"name": "Commander"}]},
        {"quantity": 2, "card": {"name": "Island"}, "categories": ["Land"]},
    ]}
    result = ThirdPartyDeckImporter(Session(Response(payload))).import_url("https://archidekt.com/decks/123/name")
    assert result.commander_text == "Commander One\nCommander Two"
    assert result.deck_text == "2 Island"


def test_rejects_unknown_url_without_request():
    session = Session(Response({}))
    with pytest.raises(DeckImportError, match="仅支持"):
        ThirdPartyDeckImporter(session).import_url("https://example.com/deck/1")
    assert session.calls == []


def test_wraps_service_failure():
    response = Response({}, requests.ConnectionError("offline"))
    with pytest.raises(DeckImportError, match="读取失败"):
        ThirdPartyDeckImporter(Session(response)).import_url("https://moxfield.com/decks/abc")
