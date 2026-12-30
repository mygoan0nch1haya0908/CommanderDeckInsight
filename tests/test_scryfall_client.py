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


@patch("app.integrations.scryfall_client.requests.post")
def test_dfc_aliases_must_agree_with_actual_reverse_even_in_cache(mock_post, tmp_path):
    payload = {"name": "Front // Back", "cmc": 1, "type_line": "Creature // Creature",
               "card_faces": [{"name": "Front"}, {"name": "Back"}]}
    response = Mock(status_code=200)
    response.json.return_value = {"data": [payload], "not_found": [{"name": "Back"}]}
    mock_post.return_value = response
    client = make_client(tmp_path)
    client.cache.set("Front // Wrong", payload)
    cards, missing = client.resolve_cards(["Front // Wrong", "Front // Back", "Back", "Front"])
    assert missing == ["Front // Wrong"]
    assert set(cards) == {"front // back", "back", "front"}


@patch("app.integrations.scryfall_client.requests.post")
def test_collection_handles_printed_name_and_punctuation_without_losing_other_cards(mock_post, tmp_path):
    response = Mock(status_code=200)
    response.json.return_value = {"data": [
        {"name": "Thassa's Oracle", "cmc": 2, "type_line": "Creature"},
        {"name": "Sol Ring", "printed_name": "太阳戒", "cmc": 1, "type_line": "Artifact"},
        {"name": "Island", "cmc": 0, "type_line": "Basic Land"}], "not_found": []}
    mock_post.return_value = response
    cards, missing = make_client(tmp_path).resolve_cards(["Thassas Oracle", "太阳戒", "Island"])
    assert not missing and cards["thassas oracle"].name == "Thassa's Oracle"
    assert cards["太阳戒"].name == "Sol Ring" and "island" in cards


@patch("app.integrations.scryfall_client.requests.post")
def test_later_batch_timeout_keeps_resolved_cards_in_report(mock_post, tmp_path):
    from app.services import analyze_deck
    response = Mock(status_code=200)
    response.json.return_value = {"data": [{"name": "Leader", "type_line": "Legendary Creature", "cmc": 1},
                                           {"name": "Island", "type_line": "Basic Land", "cmc": 0}],
                                  "not_found": []}
    mock_post.side_effect = [response, requests.Timeout()]
    client = make_client(tmp_path)
    client.COLLECTION_LIMIT = 2
    result = analyze_deck("Leader", "98 Island\n1 Missing", client)
    assert result["statistics"]["total_cards"] == 99 and result["service_errors"]
    assert "Missing" in result["service_errors"][0] and not result["is_complete"]


@patch("app.integrations.scryfall_client.requests.post")
def test_partial_bad_payload_does_not_poison_cache_or_kill_report(mock_post, tmp_path):
    from app.services import analyze_deck
    response = Mock(status_code=200)
    response.json.return_value = {"data": [{"name": "Broken", "cmc": "oops"},
                                           {"name": "Forest", "type_line": "Basic Land", "cmc": 0}], "not_found": []}
    mock_post.return_value = response
    client = make_client(tmp_path)
    result = analyze_deck("Broken", "99 Forest", client)
    assert result["statistics"]["total_cards"] == 99 and result["service_errors"]
    assert client.cache.get("Broken") is None


@patch("app.integrations.scryfall_client.requests.post")
def test_explicit_not_found_cannot_borrow_a_loose_match_from_another_request(mock_post, tmp_path):
    response = Mock(status_code=200)
    response.json.return_value = {"data": [{"name": "AB", "type_line": "Creature"}], "not_found": [{"name": "A B"}]}
    mock_post.return_value = response
    client = make_client(tmp_path)
    cards, missing = client.resolve_cards(["AB", "A B"])
    assert list(cards) == ["ab"] and missing == ["A B"]
    assert client.cache.get("A B") is None


@pytest.mark.parametrize("invalid", [{"color_identity": [{}]}, {"keywords": [42]}, {"power": "9" * 4400},
                                     {"card_faces": [{"name": "A"}, "bad"], "image_uris": {"normal": "url"}}])
@patch("app.integrations.scryfall_client.requests.post")
def test_malformed_nested_data_cannot_break_other_cards(mock_post, invalid, tmp_path):
    from app.services import analyze_deck
    response = Mock(status_code=200)
    response.json.return_value = {"data": [{"name": "Broken", "type_line": "Creature", "power": "1"} | invalid,
                                           {"name": "Forest", "type_line": "Basic Land"}], "not_found": []}
    mock_post.return_value = response
    client = make_client(tmp_path)
    result = analyze_deck("Broken", "99 Forest", client)
    assert result["statistics"]["total_cards"] == 99 and result["service_errors"]
    assert client.cache.get("Broken") is None


@patch("app.integrations.scryfall_client.requests.post", side_effect=requests.Timeout)
def test_timeout_on_two_face_name_is_not_mislabeled_as_typo(mock_post, tmp_path):
    with pytest.raises(ScryfallError) as caught:
        make_client(tmp_path).resolve_cards(["Front // Back"])
    assert not caught.value.not_found and "Front // Back" in str(caught.value)


@patch("app.integrations.scryfall_client.requests.post")
def test_cached_face_can_resolve_full_name_without_network(mock_post, tmp_path):
    client = make_client(tmp_path)
    client.cache.set("Front", {"name": "Front // Back", "type_line": "Creature // Land",
                               "card_faces": [{"name": "Front"}, {"name": "Back"}]})
    cards, missing = client.resolve_cards(["Front", "Front // Back", "Back"])
    assert len(cards) == 3 and not missing
    mock_post.assert_not_called()


@patch("app.integrations.scryfall_client.requests.post")
def test_cache_write_error_keeps_successful_response(mock_post, tmp_path):
    response = Mock(status_code=200)
    response.json.return_value = {"data": [{"name": "Island", "type_line": "Basic Land"}]}
    mock_post.return_value = response
    client = make_client(tmp_path)
    with patch.object(client.cache, "set", side_effect=OSError("read-only")):
        cards, missing = client.resolve_cards(["Island"])
    assert cards["island"].name == "Island" and not missing
