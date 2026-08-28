import pytest

from app import create_app
from app.models import CardData


CARD_FIXTURES = {
    "Krenko, Mob Boss": CardData("Krenko, Mob Boss", 4, ("R",), "Legendary Creature — Goblin Warrior", oracle_text="{T}: Create X 1/1 red Goblin creature tokens.", mana_cost="{2}{R}{R}", image_uri="https://cards.example/krenko.jpg"),
    "Sol Ring": CardData("Sol Ring", 1, (), "Artifact", oracle_text="{T}: Add {C}{C}.", mana_cost="{1}"),
    "Arcane Signet": CardData("Arcane Signet", 2, (), "Artifact", oracle_text="{T}: Add one mana of any color in your commander's color identity.", mana_cost="{2}"),
    "Mountain": CardData("Mountain", 0, ("R",), "Basic Land — Mountain", produced_mana=("R",)),
    "Counterspell": CardData("Counterspell", 2, ("U",), "Instant", mana_cost="{U}{U}"),
    "Delver of Secrets // Insectile Aberration": CardData("Delver of Secrets // Insectile Aberration", 1, ("U",), "Creature — Human Wizard // Creature — Human Insect", mana_cost="{U}"),
}


def make_land_candidates():
    legal = {"commander": "legal"}
    return [
        CardData("Plains", 0, ("W",), "Basic Land — Plains", legalities=legal, produced_mana=("W",)),
        CardData("Island", 0, ("U",), "Basic Land — Island", legalities=legal, produced_mana=("U",)),
        CardData("Swamp", 0, ("B",), "Basic Land — Swamp", legalities=legal, produced_mana=("B",)),
        CardData("Mountain", 0, ("R",), "Basic Land — Mountain", legalities=legal, produced_mana=("R",)),
        CardData("Forest", 0, ("G",), "Basic Land — Forest", legalities=legal, produced_mana=("G",)),
        CardData("Wastes", 0, (), "Basic Land — Wastes", legalities=legal, produced_mana=("C",)),
        CardData("Command Tower", 0, (), "Land", oracle_text="{T}: Add one mana of any color in your commander's color identity.", legalities=legal, produced_mana=("W", "U", "B", "R", "G")),
        CardData("Breeding Pool", 0, ("U", "G"), "Land — Forest Island", oracle_text="As Breeding Pool enters, you may pay 2 life. If you don't, it enters tapped.", legalities=legal, produced_mana=("U", "G"), prices={"usd": "18"}),
        CardData("Hallowed Fountain", 0, ("W", "U"), "Land — Plains Island", oracle_text="As Hallowed Fountain enters, you may pay 2 life. If you don't, it enters tapped.", legalities=legal, produced_mana=("W", "U")),
        CardData("Raffine's Tower", 0, ("W", "U", "B"), "Land — Plains Island Swamp", oracle_text="Raffine's Tower enters tapped.", legalities=legal, produced_mana=("W", "U", "B")),
        CardData("Flooded Strand", 0, (), "Land", oracle_text="{T}, Pay 1 life, Sacrifice Flooded Strand: Search your library for a Plains or Island land card.", legalities=legal),
        CardData("Fabled Passage", 0, (), "Land", oracle_text="{T}, Sacrifice Fabled Passage: Search your library for a basic land card.", legalities=legal),
        CardData("Ancient Tomb", 0, (), "Land", oracle_text="{T}: Add {C}{C}.", legalities=legal, produced_mana=("C",), prices={"usd": "90"}),
        CardData("War Room", 0, (), "Land", oracle_text="{T}: Add {C}.", legalities=legal, produced_mana=("C",)),
        CardData("Tundra", 0, ("W", "U"), "Land — Plains Island", legalities=legal, produced_mana=("W", "U"), prices={"usd": "500"}, reserved=True),
    ]


class FakeClient:
    def get_card(self, name):
        from app.integrations.scryfall_client import CardNotFoundError
        pool = CARD_FIXTURES | {card.name: card for card in make_land_candidates()}
        if name not in pool:
            raise CardNotFoundError(name)
        return pool[name]

    def get_cards(self, names):
        pool = {card.name: card for card in make_land_candidates()}
        return [pool[name] for name in names if name in pool]


@pytest.fixture
def fake_client():
    return FakeClient()


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "SCRYFALL_CACHE_DIR": str(tmp_path), "SCRYFALL_CLIENT_FACTORY": FakeClient,
                       "LAND_CANDIDATE_FACTORY": make_land_candidates})


@pytest.fixture
def client(app):
    return app.test_client()
