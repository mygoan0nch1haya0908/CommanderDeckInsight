from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DeckEntry:
    name: str
    quantity: int
    lines: tuple[int, ...] = ()


@dataclass(frozen=True)
class ParseIssue:
    line_number: int
    raw_line: str
    message: str


@dataclass
class ParseResult:
    entries: list[DeckEntry] = field(default_factory=list)
    issues: list[ParseIssue] = field(default_factory=list)
    duplicate_names: list[str] = field(default_factory=list)
    commanders: list[DeckEntry] = field(default_factory=list)
    ignored_sections: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CardData:
    name: str
    mana_value: float
    color_identity: tuple[str, ...]
    type_line: str
    oracle_text: str = ""
    mana_cost: str = ""
    legalities: dict[str, str] = field(default_factory=dict)
    image_uri: str | None = None
    card_faces: tuple[dict[str, Any], ...] = ()
    produced_mana: tuple[str, ...] = ()
    prices: dict[str, str | None] = field(default_factory=dict)
    reserved: bool = False
    power: str | None = None
    keywords: tuple[str, ...] = ()
    colors: tuple[str, ...] = ()

    @property
    def front_type(self) -> str:
        return self.type_line.split(" // ", 1)[0]

    @property
    def front_text(self) -> str:
        if self.card_faces:
            return str(self.card_faces[0].get("oracle_text") or "")
        return self.oracle_text


@dataclass(frozen=True)
class ResolvedEntry:
    entry: DeckEntry
    card: CardData


@dataclass(frozen=True)
class AnalysisIssue:
    level: str
    code: str
    message: str


@dataclass(frozen=True)
class TagEvidence:
    reason: str
    source: str
    confidence: str


@dataclass(frozen=True)
class CardTag:
    key: str
    label: str
    evidence: tuple[TagEvidence, ...]
    confidence: str


@dataclass(frozen=True)
class CardClassification:
    card_name: str
    quantity: int
    tags: tuple[CardTag, ...]


@dataclass(frozen=True)
class ComboMatch:
    combo_id: str
    name: str
    category: str
    required_cards: tuple[str, ...]
    present_cards: tuple[str, ...]
    missing_cards: tuple[str, ...]
    commander_participates: bool
    total_mana: int
    colors: tuple[str, ...]
    zones: tuple[str, ...]
    prerequisites: tuple[str, ...]
    is_infinite: bool
    wins_directly: bool
    win_method: str
    description: str
    earliest_turn: int
    confidence: str
    evidence: str

    @property
    def is_complete(self) -> bool:
        return not self.missing_cards

    @property
    def is_win_route(self) -> bool:
        return self.is_complete and self.wins_directly and self.category != "synergy"

    def library_requirements(self, commander_names: set[str]) -> tuple[str, ...]:
        return tuple(name for name in self.required_cards if name.casefold() not in commander_names)


@dataclass(frozen=True)
class WinTurnAdjustment:
    key: str
    turns: int
    reason: str


@dataclass(frozen=True)
class WinTurnEstimate:
    available: bool
    fastest_turn: int | None
    expected_range: tuple[int, int] | None
    primary_route: str | None
    consistency: str
    confidence: str
    base_turn: int | None
    adjustments: tuple[WinTurnAdjustment, ...]
    accelerators: tuple[str, ...]
    delays: tuple[str, ...]
    message: str


@dataclass(frozen=True)
class LandRecommendation:
    name: str
    quantity: int
    reason: str
    colors: tuple[str, ...]
    categories: tuple[str, ...]
    enters_tapped: bool
    price_usd: str | None
    expensive: bool
    reserved: bool
    alternatives: tuple[str, ...]


@dataclass(frozen=True)
class LandPlan:
    success: bool
    error: str | None
    current_valid_cards: int
    commander_count: int
    missing_slots: int
    current_land_count: int
    added_land_count: int
    final_total: int
    demand: dict[str, float]
    sources_before: dict[str, int]
    sources_after: dict[str, int]
    recommendations: tuple[LandRecommendation, ...]
    tapped_count: int
    basic_count: int
    nonbasic_count: int
    utility_count: int
    fetch_count: int
    fetchable_target_count: int
    risks: tuple[str, ...]


@dataclass(frozen=True)
class ScoreDimension:
    key: str
    label: str
    score: float
    weight: float
    contribution: float
    explanation: str


@dataclass(frozen=True)
class PowerScore:
    final_score: float
    weighted_raw: float
    dimensions: tuple[ScoreDimension, ...]
    increases: tuple[str, ...]
    decreases: tuple[str, ...]
    disclaimer: str


@dataclass(frozen=True)
class SaltContribution:
    card_name: str
    score: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class SaltScore:
    score: int
    level: str
    raw_score: float
    top_cards: tuple[SaltContribution, ...]
    tag_contributions: dict[str, float]
    disclaimer: str


@dataclass(frozen=True)
class BracketResult:
    bracket: int
    label: str
    triggers: tuple[str, ...]
    game_changers: tuple[str, ...]
    uncertainty: tuple[str, ...]
    disclaimer: str


@dataclass(frozen=True)
class SimulationResult:
    available: bool
    trials: int
    seed: int
    turn_probabilities: dict[int, float]
    route_probabilities: dict[str, dict[int, float]]
    message: str


@dataclass(frozen=True)
class ImportedDeck:
    source: str
    source_url: str
    name: str
    commander_text: str
    deck_text: str


@dataclass(frozen=True)
class DeckComparison:
    left_name: str
    right_name: str
    metrics: tuple[tuple[str, str, str], ...]
    tag_differences: tuple[tuple[str, int, int], ...]
    summary: tuple[str, ...]
