import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from app.models import ComboMatch, ResolvedEntry, SimulationResult

DEFAULT_SIMULATION_PATH = Path(__file__).parents[1] / "config" / "simulation.json"


def load_simulation_config(path: str | Path = DEFAULT_SIMULATION_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def simulate_combo_access(deck: list[ResolvedEntry], commanders: list[ResolvedEntry], combos: list[ComboMatch],
                          config: dict[str, Any]) -> SimulationResult:
    routes = [item for item in combos if item.wins_directly and item.category != "synergy"]
    if not routes:
        return SimulationResult(False, int(config["trials"]), int(config["seed"]), {}, {},
                                "没有可靠制胜路线，因此不生成组件集齐概率。")
    library: list[str] = []
    for item in deck:
        library.extend([item.card.name.casefold()] * item.entry.quantity)
    deck_size = int(config["deck_size"])
    library.extend(["__other__"] * max(0, deck_size - len(commanders) - len(library)))
    commander_names = {item.card.name.casefold() for item in commanders}
    turns = [int(turn) for turn in config["turns"]]
    trials = int(config["trials"])
    rng = random.Random(int(config["seed"]))
    route_hits = {route.name: Counter() for route in routes}
    for _ in range(trials):
        shuffled = rng.sample(library, len(library))
        for turn in turns:
            seen = set(shuffled[:min(len(shuffled), int(config["opening_hand"]) + turn - 1)])
            for route in routes:
                needed = {name.casefold() for name in route.required_cards if name.casefold() not in commander_names}
                if needed <= seen:
                    route_hits[route.name][turn] += 1
    route_probabilities = {
        name: {turn: round(hits[turn] / trials * 100, 2) for turn in turns}
        for name, hits in route_hits.items()
    }
    combined = {turn: max((values[turn] for values in route_probabilities.values()), default=0.0) for turn in turns}
    return SimulationResult(True, trials, int(config["seed"]), combined, route_probabilities,
                            "模拟仅估算自然抓牌集齐已知组件的概率，不理解 Mulligan、Tutor、Ramp 或复杂出牌顺序。")
