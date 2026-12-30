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


def test_moxfield_keeps_companion_out_of_command_zone():
    payload = {"commanders": ["Pilot"], "companions": ["Companion"], "mainboard": ["Island"]}
    deck = ThirdPartyDeckImporter(Session(Response(payload))).import_url("https://moxfield.com/decks/abc")
    assert deck.commander_text == "Pilot"


def test_archidekt_excludes_out_of_deck_categories_and_explicit_commander():
    payload = {"commanders": ["Pilot"], "categories": [{"name": "Ideas", "includedInDeck": False}],
               "cards": [{"name": name, "categories": [category]} for name, category in [
                   ("Pilot", "Creature"), ("A", "Sideboard"), ("B", "Maybeboard"), ("C", "Ideas"),
                   ("D", "Companion"), ("Island", "Land")]]}
    deck = ThirdPartyDeckImporter(Session(Response(payload))).import_url("https://archidekt.com/decks/123")
    assert deck.commander_text == "Pilot" and deck.deck_text == "1 Island"


@pytest.mark.parametrize("bad", [None, [], {"commanders": ["A"], "mainboard": [{"name": "B", "quantity": -2}]},
                                 {"commanders": ["A", "B", "C"], "mainboard": ["Island"]}])
def test_malformed_exports_do_not_crash_or_silently_truncate(bad):
    with pytest.raises(DeckImportError):
        ThirdPartyDeckImporter(Session(Response(bad))).import_url("https://moxfield.com/decks/abc")


def test_archidekt_obeys_excluded_flags_in_nested_categories_and_single_labels():
    payload = {"cards": [{"name": "Pilot", "categories": "Commander"},
                         {"name": "Forest", "categories": ["Land"]},
                         {"name": "Island", "categories": "Sideboard"},
                         {"name": "Mountain", "categories": [{"name": "Ideas", "includedInDeck": False}]}]}
    result = ThirdPartyDeckImporter(Session(Response(payload))).import_url("https://archidekt.com/decks/123")
    assert result.commander_text == "Pilot" and result.deck_text == "1 Forest"


def test_moxfield_nested_boards_only_read_commanders_and_main():
    payload = {"boards": {"commanders": {"cards": {"a": {"card": {"name": "Pilot"}}}},
                          "mainboard": {"cards": {"b": {"card": {"name": "Forest"}, "quantity": 99}}},
                          "sideboard": {"cards": {"c": {"card": {"name": "Island"}}}}}}
    result = ThirdPartyDeckImporter(Session(Response(payload))).import_url("https://moxfield.com/decks/abc")
    assert result.commander_text == "Pilot" and result.deck_text == "99 Forest"
