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
    routes = [item for item in combos if item.is_win_route]
    if not routes:
        return SimulationResult(False, int(config["trials"]), int(config["seed"]), {}, {},
                                "没有可靠制胜路线，因此不生成组件集齐概率。")
    counts = Counter()
    for item in deck:
        counts[item.card.name.casefold()] += item.entry.quantity
    counts["__other__"] += max(0, int(config["deck_size"]) - len(commanders) - counts.total())
    library = sorted(counts)
    quantities = [counts[name] for name in library]
    commander_names = {item.card.name.casefold() for item in commanders}
    turns = [int(turn) for turn in config["turns"]]
    trials = int(config["trials"])
    rng = random.Random(int(config["seed"]))
    requirements = {route.name: {n.casefold() for n in route.library_requirements(commander_names)} for route in routes}
    route_hits = {name: Counter() for name in requirements}
    any_hits = Counter()
    draw_count = min(counts.total(), int(config["opening_hand"]) + max(turns) - 1)
    for _ in range(trials):
        shuffled = rng.sample(library, draw_count, counts=quantities)
        for turn in turns:
            seen = set(shuffled[:int(config["opening_hand"]) + turn - 1])
            found = False
            for name, needed in requirements.items():
                if needed <= seen:
                    route_hits[name][turn] += 1
                    found = True
            any_hits[turn] += found
    route_probabilities = {
        name: {turn: round(hits[turn] / trials * 100, 2) for turn in turns}
        for name, hits in route_hits.items()
    }
    combined = {turn: round(any_hits[turn] / trials * 100, 2) for turn in turns}
    return SimulationResult(True, trials, int(config["seed"]), combined, route_probabilities,
                            "每次抽样只要集齐任一已知制胜路线就记一次。只含自然抓牌，未模拟调度、导师、加速和实际施放。")
