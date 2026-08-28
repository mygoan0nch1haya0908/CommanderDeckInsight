import pytest

from app.sharing import ShareTokenError, create_share_token, read_share_token


def test_share_token_round_trip_without_storage():
    token = create_share_token("secret", "Krenko, Mob Boss", "1 Sol Ring")
    assert read_share_token("secret", token) == ("Krenko, Mob Boss", "1 Sol Ring")


def test_share_token_rejects_tampering():
    token = create_share_token("secret", "Krenko, Mob Boss", "1 Sol Ring")
    with pytest.raises(ShareTokenError):
        read_share_token("secret", token + "changed")
