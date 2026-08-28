from app.analysis.combo_detector import detect_combos, load_combo_config, merge_combo_configs
from app.analysis.monte_carlo import load_simulation_config, simulate_combo_access
from app.models import CardData, DeckEntry, ResolvedEntry


def entry(name, quantity=1):
    return ResolvedEntry(DeckEntry(name, quantity), CardData(name, 1, (), "Instant"))


def test_fixed_seed_is_deterministic_and_runs_ten_thousand_trials():
    combos, _ = detect_combos([entry("Thassa's Oracle"), entry("Demonic Consultation")], [], load_combo_config())
    first = simulate_combo_access([entry("Thassa's Oracle"), entry("Demonic Consultation")], [], combos, load_simulation_config())
    second = simulate_combo_access([entry("Thassa's Oracle"), entry("Demonic Consultation")], [], combos, load_simulation_config())
    assert first == second
    assert first.trials >= 10000
    assert set(first.turn_probabilities) == {4, 5, 6, 7, 8, 10}


def test_probability_does_not_decrease_over_time():
    combos, _ = detect_combos([entry("Thassa's Oracle"), entry("Demonic Consultation")], [], load_combo_config())
    result = simulate_combo_access([entry("Thassa's Oracle"), entry("Demonic Consultation")], [], combos, load_simulation_config())
    values = list(result.turn_probabilities.values())
    assert values == sorted(values)


def test_no_route_does_not_invent_probability():
    result = simulate_combo_access([entry("Sol Ring")], [], [], load_simulation_config())
    assert not result.available and not result.turn_probabilities


def test_additional_combo_source_overrides_by_id():
    base = {"version":1,"combos":[{"id":"x","name":"Old"}]}
    local = {"version":2,"combos":[{"id":"x","name":"New"},{"id":"y","name":"Extra"}]}
    merged = merge_combo_configs(base, local)
    assert [item["name"] for item in merged["combos"]] == ["New", "Extra"]
