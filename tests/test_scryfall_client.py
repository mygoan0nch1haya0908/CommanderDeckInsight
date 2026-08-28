from unittest.mock import Mock, patch

import pytest
import requests

from app.integrations.cache import JsonCache
from app.integrations.scryfall_client import CardNotFoundError, ScryfallClient, ScryfallError


def make_client(tmp_path):
    return ScryfallClient(JsonCache(tmp_path), "Test/1.0", timeout=1)


@patch("app.integrations.scryfall_client.requests.get")
def test_fetches_and_caches_card(mock_get, tmp_path):
    response = Mock(status_code=200)
    response.json.return_value = {"name": "Sol Ring", "cmc": 1, "color_identity": [], "type_line": "Artifact", "image_uris": {"normal": "https://example/card.jpg"}}
    response.raise_for_status.return_value = None
    mock_get.return_value = response
    client = make_client(tmp_path)
    assert client.get_card("Sol Ring").name == "Sol Ring"
    assert client.get_card("Sol Ring").image_uri == "https://example/card.jpg"
    assert mock_get.call_count == 1


@patch("app.integrations.scryfall_client.requests.get")
def test_does_not_cache_not_found(mock_get, tmp_path):
    mock_get.return_value = Mock(status_code=404)
    client = make_client(tmp_path)
    with pytest.raises(CardNotFoundError): client.get_card("Missing")
    with pytest.raises(CardNotFoundError): client.get_card("Missing")
    assert mock_get.call_count == 2


@patch("app.integrations.scryfall_client.requests.get", side_effect=requests.Timeout)
def test_network_failure_is_friendly(mock_get, tmp_path):
    with pytest.raises(ScryfallError, match="暂时无法连接"):
        make_client(tmp_path).get_card("Sol Ring")


@patch("app.integrations.scryfall_client.requests.post")
def test_collection_fetches_multiple_cards_in_one_request(mock_post, tmp_path):
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"data": [
        {"name": "Plains", "cmc": 0, "color_identity": ["W"], "type_line": "Basic Land — Plains"},
        {"name": "Island", "cmc": 0, "color_identity": ["U"], "type_line": "Basic Land — Island"},
    ], "not_found": []}
    mock_post.return_value = response
    client = make_client(tmp_path)
    assert [card.name for card in client.get_cards(["Plains", "Island"])] == ["Plains", "Island"]
    assert mock_post.call_count == 1
    client.get_cards(["Plains", "Island"])
    assert mock_post.call_count == 1


@patch("app.integrations.scryfall_client.requests.post")
def test_bulk_resolution_chunks_full_deck_and_preserves_not_found(mock_post, tmp_path):
    names = [f"Card {index}" for index in range(76)] + ["Missing Card"]

    def collection_response(*_args, **kwargs):
        requested = [item["name"] for item in kwargs["json"]["identifiers"]]
        response = Mock(status_code=200)
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "data": [
                {"name": name, "cmc": 1, "color_identity": [], "type_line": "Artifact"}
                for name in requested if name != "Missing Card"
            ],
            "not_found": [{"name": name} for name in requested if name == "Missing Card"],
        }
        return response

    mock_post.side_effect = collection_response
    cards, not_found = make_client(tmp_path).resolve_cards(names)
    assert len(cards) == 76
    assert not_found == ["Missing Card"]
    assert mock_post.call_count == 2
    assert all(len(call.kwargs["json"]["identifiers"]) <= 75 for call in mock_post.call_args_list)


@patch("app.integrations.scryfall_client.requests.post")
def test_bulk_resolution_reports_rate_limit_accurately(mock_post, tmp_path):
    response = Mock(status_code=429)
    response.raise_for_status.side_effect = requests.HTTPError(response=response)
    mock_post.return_value = response
    with pytest.raises(ScryfallError, match="请求过于频繁"):
        make_client(tmp_path).resolve_cards(["Haywire Mite"])


@patch("app.integrations.scryfall_client.requests.post")
def test_bulk_resolution_maps_transform_card_faces_and_full_names(mock_post, tmp_path):
    response = Mock(status_code=200)
    response.raise_for_status.return_value = None
    response.json.return_value = {"data": [
        {
            "name": "Delver of Secrets // Insectile Aberration", "cmc": 1,
            "color_identity": ["U"], "type_line": "Creature — Human Wizard // Creature — Human Insect",
            "card_faces": [{"name": "Delver of Secrets"}, {"name": "Insectile Aberration"}],
        },
        {
            "name": "Invasion of Ikoria // Zilortha, Apex of Ikoria", "cmc": 2,
            "color_identity": ["G"], "type_line": "Battle — Siege // Legendary Creature — Dinosaur",
            "card_faces": [{"name": "Invasion of Ikoria"}, {"name": "Zilortha, Apex of Ikoria"}],
        },
    ], "not_found": []}
    mock_post.return_value = response
    names = [
        "Delver of Secrets",
        "Insectile Aberration",
        "Invasion of Ikoria // Zilortha, Apex of Ikoria",
    ]
    client = make_client(tmp_path)
    cards, not_found = client.resolve_cards(names)
    assert not_found == []
    assert cards["delver of secrets"].name == "Delver of Secrets // Insectile Aberration"
    assert cards["insectile aberration"].name == "Delver of Secrets // Insectile Aberration"
    assert cards["invasion of ikoria // zilortha, apex of ikoria"].name == "Invasion of Ikoria // Zilortha, Apex of Ikoria"
    requested = [item["name"] for item in mock_post.call_args.kwargs["json"]["identifiers"]]
    assert requested == ["Delver of Secrets", "Insectile Aberration", "Invasion of Ikoria"]

    client.resolve_cards(names)
    assert mock_post.call_count == 1
