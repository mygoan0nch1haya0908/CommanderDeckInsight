"""估算单一目标上的战斗压力。这里不推断整桌胜利，也不把异能伤害当成攻击。"""

import json
import math
import random
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.models import CardData, ResolvedEntry

DEFAULT_PATH = Path(__file__).parents[1] / "config" / "combat.json"
COUNTS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
TOKEN = re.compile(r"create (a|an|one|two|three|four|five|six|\d+) (\d+)/\d+ ([^.\n]*?)creature tokens?\b")
EVASION = {"flying", "menace", "trample", "shadow", "horsemanship", "fear", "intimidate", "skulk"}


def load_combat_config(path: str | Path = DEFAULT_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class CommanderClock:
    name: str
    damage_per_attack: int
    attacks: int
    first_attack: int
    earliest_lethal: int


@dataclass(frozen=True)
class Checkpoint:
    turn: int
    weight: float
    damage: float
    pressure: float
    evasive_pressure: float
    score: float


@dataclass(frozen=True)
class CombatAnalysis:
    score: float
    commanders: tuple[CommanderClock, ...]
    checkpoints: tuple[Checkpoint, ...]
    sources: tuple[str, ...]
    skipped: tuple[str, ...]
    trials: int
    seed: int
    life: int
    commander_damage: int
    evasion_share: float
    missing_slots: int


@dataclass(frozen=True)
class Attacker:
    power: int
    count: int = 1
    commander: str = ""
    strikes: int = 1
    haste: bool = False
    evasive: bool = False


@dataclass(frozen=True)
class Play:
    name: str
    cost: int
    attackers: tuple[Attacker, ...]
    anthem: int = 0
    equipment: int = 0
    burst: int = 0
    extra_combat: bool = False

    @property
    def priority(self) -> tuple:
        # 先施放可用指挥官，再部署有身材的威胁，最后使用增幅。
        return (not any(a.commander for a in self.attackers), not self.attackers,
                -sum(a.power * a.strikes * a.count for a in self.attackers), self.cost,
                tuple((a.power, a.count, a.strikes, a.haste, a.evasive) for a in self.attackers),
                self.anthem, self.equipment, self.burst, self.extra_combat)


def _attacker(card: CardData, commander: bool, skipped: list[str]) -> Attacker | None:
    if "Creature" not in card.front_type:
        return None
    text = re.sub(r"\([^)]*\)", "", card.front_text.casefold()).strip()
    # Scryfall 的 keywords 也会列出授予其他生物的异能，优先读取自身关键词行。
    keywords = {part.strip(" .") for line in text.splitlines()
                if not re.search(r"\b(gains?|gets?|has|have|loses?|with|choose)\b", line)
                for part in line.split(",")}
    if not text:
        keywords.update(key.casefold() for key in card.keywords)
    if "defender" in keywords or re.search(r"(?:this creature|" + re.escape(card.name.casefold()) + r") can't attack", text):
        skipped.append(f"{card.name}（守军或攻击限制）")
        return None
    if "infect" in keywords or not str(card.power).isdigit():
        skipped.append(f"{card.name}（侵染或力量不确定）")
        return None
    unblocked = "this creature can't be blocked" in text or f"{card.name.casefold()} can't be blocked" in text
    return Attacker(int(card.power), commander=card.name if commander else "",
                    strikes=2 if "double strike" in keywords else 1, haste="haste" in keywords,
                    evasive=bool(keywords & EVASION) or unblocked)


def _read_play(card: CardData, commander: bool, skipped: list[str]) -> Play | None:
    text = card.front_text.casefold()
    cost = math.ceil(card.mana_value)
    body = _attacker(card, commander, skipped)
    attackers = [body] if body else []
    # 仅处理直接结算或进场时制造的固定身材衍生物。
    for line in text.splitlines():
        if not re.match(r"^(?:when (?:this [\w ]+|" + re.escape(card.name.casefold()) + r") enters(?: the battlefield)?, )?create ", line):
            continue
        if match := TOKEN.match(line, line.index("create ")):
            count = int(match[1]) if match[1].isdigit() else COUNTS[match[1]]
            abilities = line[match.end():].split(".")[0]
            attackers.append(Attacker(int(match[2]), count, strikes=2 if "double strike" in abilities else 1,
                                      haste="haste" in abilities, evasive=any(k in abilities for k in EVASION)))
    if "creature token" in text and "create" in text and len(attackers) == int(body is not None):
        skipped.append(f"{card.name}（条件或可变衍生物未展开）")

    anthem = equipment = burst = 0
    team = re.search(r"^creatures you control get \+(\d+)/[+-]\d+([^.\n]*)", text, re.M)
    if team:
        if "until end of turn" in team[2]:
            burst = int(team[1])
        elif not team[2]:
            anthem = int(team[1])
    bonus = re.search(r"^(equipped|enchanted) creature gets \+(\d+)/[+-]\d+", text, re.M)
    if bonus:
        equip = re.search(r"^equip \{(\d+)\}", text, re.M)
        if bonus[1] == "enchanted" or equip:
            equipment = int(bonus[2])
            cost += int(equip[1]) if equip else 0
    extra = ("Sorcery" in card.front_type and "additional combat phase" in text and "untap" in text)
    if not (attackers or anthem or equipment or burst or extra):
        return None
    return Play(card.name, cost, tuple(attackers), anthem, equipment, burst, extra)


def _describe(play: Play, quantity: int) -> str:
    reasons = [f"力量 {a.power} × {a.count}" + (" · 连击" if a.strikes == 2 else "")
               + (" · 敏捷" if a.haste else "") + (" · 穿透" if a.evasive else "") for a in play.attackers]
    for amount, label in ((play.anthem, "全队"), (play.equipment, "单体"), (play.burst, "本回合全队")):
        if amount:
            reasons.append(f"{label} +{amount}")
    if play.extra_combat:
        reasons.append("额外战斗")
    return f"{play.name} × {quantity}（{play.cost} 费） · " + "，".join(reasons)


def _trial(draws: list[Play | None], command: list[Play], turns: list[int], config: dict[str, Any]):
    hand = command.copy()
    board: list[Attacker] = []
    leader_damage: Counter[str] = Counter()
    evasive_leader_damage: Counter[str] = Counter()
    attached: Counter[int] = Counter()
    anthem = damage = evasive = 0
    starting = config["opening_hand"]
    hand.extend(p for p in draws[:starting] if p)
    for turn in range(1, turns[-1] + 1):
        if play := draws[starting + turn - 1]:
            hand.append(play)
        mana, burst, combats = turn, 0, 1
        summoning_sick = []
        for play in sorted(hand, key=lambda p: p.priority):
            needs_target = play.equipment or play.burst or play.extra_combat
            if play.cost > mana or (needs_target and not board):
                continue
            mana -= play.cost
            hand.remove(play)
            for attacker in play.attackers:
                (board if attacker.haste else summoning_sick).append(attacker)
            anthem += play.anthem
            if play.equipment:
                # 每次施放时固定目标，已付过费用的单体增幅不会自动转移。
                target = max(range(len(board)), key=lambda i: (bool(board[i].commander), board[i].strikes, board[i].power))
                attached[target] += play.equipment
            burst += play.burst
            combats += int(play.extra_combat)

        # 装备、灵气只增幅一名攻击者。伙伴分别累计，衍生物不会继承指挥官身份。
        for index, attacker in enumerate(board):
            value = (attacker.power + anthem + burst) * attacker.count + attached[index]
            value *= attacker.strikes * combats
            damage += value
            if attacker.evasive:
                evasive += value
            if attacker.commander:
                leader_damage[attacker.commander] += value
                if attacker.evasive:
                    evasive_leader_damage[attacker.commander] += value
        board.extend(summoning_sick)
        if turn in turns:
            yield (turn, damage, _pressure(damage, leader_damage, config),
                   _pressure(evasive, evasive_leader_damage, config))


def _pressure(damage: int, leaders: Counter[str], config: dict[str, Any]) -> float:
    leader = max(leaders.values(), default=0)
    return min(1.0, max(damage / config["life"], leader / config["commander_damage"]))


def analyze_combat(deck: list[ResolvedEntry], commanders: list[ResolvedEntry], config: dict[str, Any]) -> CombatAnalysis:
    """固定种子、固定展开预算，逐次封顶后再平均，避免极端样本拉高分数。"""
    turns = sorted(int(t) for t in config["checkpoints"])
    trials, seed = config["trials"], config["seed"]
    threshold, share = config["commander_damage"], config["evasion_share"]
    library: list[Play | None] = []
    command: list[Play] = []
    clocks, sources, skipped = [], [], []
    for commander, entries in ((True, commanders), (False, sorted(deck, key=lambda e: e.card.name))):
        for item in entries:
            play = _read_play(item.card, commander, skipped)
            if not commander:
                library.extend([play] * min(config["deck_size"], item.entry.quantity))
            if play is None:
                continue
            sources.append(_describe(play, item.entry.quantity))
            if commander:
                command.append(play)
                for a in play.attackers:
                    if a.commander and a.power:
                        hit = a.power * a.strikes
                        attacks = math.ceil(threshold / hit)
                        first = max(1, play.cost) + int(not a.haste)
                        clocks.append(CommanderClock(a.commander, hit, attacks, first, first + attacks - 1))

    seen = config["opening_hand"] + turns[-1]
    missing = max(0, config["deck_size"] - len(commanders) - len(library))
    library.extend([None] * max(missing, seen - len(library)))
    # 等效替换不应改变其余卡牌的抽样位置。
    library.sort(key=lambda p: (p is None, p.priority if p else ()))
    rng = random.Random(seed)
    totals = {turn: Counter() for turn in turns}
    if any(p and p.attackers for p in command + library):
        for _ in range(trials):
            for turn, damage, pressure, evasive in _trial(rng.sample(library, seen), command, turns, config):
                totals[turn]["damage"] += damage
                totals[turn]["pressure"] += pressure
                totals[turn]["evasive"] += evasive
                totals[turn]["score"] += 10 * ((1 - share) * pressure + share * evasive)
    weights = config["checkpoints"]
    checkpoints = tuple(
        Checkpoint(turn, weights[str(turn)] / sum(weights.values()),
                   round(total["damage"] / trials, 2), round(total["pressure"] / trials, 4),
                   round(total["evasive"] / trials, 4), round(total["score"] / trials, 2))
        for turn, total in totals.items()
    )
    score = round(sum(point.weight * point.score for point in checkpoints), 2)
    return CombatAnalysis(score, tuple(clocks), checkpoints, tuple(sources), tuple(skipped),
                          trials, seed, config["life"], threshold, share, missing)
