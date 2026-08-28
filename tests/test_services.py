from app.services import analyze_deck


def test_analysis_resolves_entire_deck_through_bulk_client(fake_client):
    class BulkOnlyClient:
        calls = 0

        def resolve_cards(self, names):
            self.calls += 1
            cards = {name.casefold(): fake_client.get_card(name) for name in names}
            return cards, []

        def get_card(self, _name):
            raise AssertionError("完整牌表不应逐张请求 Scryfall")

    client = BulkOnlyClient()
    report = analyze_deck("Krenko, Mob Boss", "1 Sol Ring\n1 Arcane Signet\n97 Mountain", client)
    assert client.calls == 1
    assert report["statistics"]["total_cards"] == 100
    assert report["service_errors"] == []
