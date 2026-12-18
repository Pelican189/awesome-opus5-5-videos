"""Team comps: your own list (comps.txt) plus comps built from the set's traits.

Your own list wins: paste the comps you like from a meta site into comps.txt,
one per line, in this form:

    Comp name: Unit1, Unit2, Unit3 | carry: Unit1 | items: Item A, Item B, Item C

`carry` and `items` are optional. Lines starting with # are ignored.

When comps.txt is empty, the app still builds trait-based comps from the
game data. Those are sensible boards for the current set, not meta-tested
ones.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .data import GameData, Champion
from . import items as itemlogic

USER_COMPS_FILE = Path(__file__).resolve().parent.parent / "comps.txt"


@dataclass
class Comp:
    name: str
    units: list[str]                 # champion apiNames, final board
    carry: str | None = None         # champion apiName
    carry_items: list[str] = field(default_factory=list)  # item apiNames, best first
    tank: str | None = None
    tank_items: list[str] = field(default_factory=list)
    source: str = "auto"             # "auto" or "yours"

    def target_traits(self, data: GameData) -> dict[str, int]:
        """The trait breakpoints this board reaches."""
        out = {}
        for t, n in data.trait_counts(self.units).items():
            tr = data.traits.get(t)
            if tr and not tr.unique:
                bp = tr.active_breakpoint(n)
                if bp:
                    out[t] = bp
        return out

    def to_json(self, data: GameData) -> dict:
        def nm(a):
            c = data.champions.get(a)
            return c.name if c else a

        def inm(a):
            i = data.items.get(a)
            return i.name if i else a

        return {
            "name": self.name,
            "source": self.source,
            "units": [nm(u) for u in self.units],
            "carry": nm(self.carry) if self.carry else None,
            "carry_items": [inm(i) for i in self.carry_items],
            "tank": nm(self.tank) if self.tank else None,
            "tank_items": [inm(i) for i in self.tank_items],
            "traits": self.target_traits(data),
        }


def _fill_items(comp: Comp, data: GameData) -> Comp:
    """Pick carry / tank and their items when the comp doesn't say."""
    champs = [data.champions[u] for u in comp.units if u in data.champions]
    if not champs:
        return comp
    if not comp.carry:
        carries = [c for c in champs if c.is_carry] or champs
        comp.carry = max(carries, key=lambda c: (c.cost, c.name)).api
    if not comp.tank:
        tanks = [c for c in champs if c.is_tank and c.api != comp.carry]
        if tanks:
            comp.tank = max(tanks, key=lambda c: (c.cost, c.name)).api
    traits = set(comp.target_traits(data))
    carry = data.champions.get(comp.carry)
    if not comp.carry_items and carry:
        profile = itemlogic.profile_for(carry)
        comp.carry_items = [i.api for i in itemlogic.best_items(data, profile, traits, n=3)]
    if not comp.tank_items and comp.tank:
        comp.tank_items = [i.api for i in itemlogic.best_items(data, "tank", traits, n=3,
                                                               exclude=set(comp.carry_items))]
    return comp


# --- comps built from traits ---------------------------------------------------

def auto_comps(data: GameData, board_size: int = 8, limit: int = 30) -> list[Comp]:
    """One comp per strong trait: that trait's best units, topped up with
    units that complete other trait breakpoints."""
    champs = list(data.champions.values())
    comps: list[Comp] = []
    for trait in data.traits.values():
        if trait.unique:
            continue
        members = sorted([c for c in champs if trait.name in c.traits], key=lambda c: (-c.cost, c.name))
        # The highest breakpoint we can reach while leaving room for frontline/flex.
        reachable = [b for b in trait.breakpoints if b <= min(len(members), board_size - 1)]
        if not reachable or reachable[-1] < 2:
            continue
        small = [b for b in reachable if b <= 6]  # 7+ verticals are rarely the plan
        target = small[-1] if small else reachable[0]
        core = members[:target]
        board = _top_up(data, core, champs, board_size)
        core_carries = [c for c in core if c.is_carry]
        carry = max(core_carries, key=lambda c: (c.cost, c.name)).api if core_carries else None
        comp = _fill_items(Comp(name="", units=[c.api for c in board], carry=carry), data)
        carry = data.champions.get(comp.carry)
        comp.name = f"{trait.name} {target}" + (f" · {carry.name} carry" if carry else "")
        comps.append(comp)
    # Drop near-duplicate boards.
    uniq: list[Comp] = []
    for c in sorted(comps, key=lambda c: -_board_strength(data, c.units)):
        if all(len(set(c.units) & set(u.units)) < 6 for u in uniq):
            uniq.append(c)
    return uniq[:limit]


def _board_strength(data: GameData, units: list[str]) -> float:
    counts = data.trait_counts(units)
    score = 0.0
    for t, n in counts.items():
        tr = data.traits.get(t)
        if not tr:
            continue
        bp = tr.active_breakpoint(n)
        if bp:
            idx = tr.breakpoints.index(bp) + 1
            score += idx * (1.5 if not tr.unique else 0.5)
    score += sum(data.champions[u].cost for u in units if u in data.champions) * 0.3
    return score


def _top_up(data: GameData, core: list[Champion], pool: list[Champion], size: int) -> list[Champion]:
    board = list(core)
    while len(board) < size:
        best, best_gain = None, -1e9
        cur = _board_strength(data, [c.api for c in board])
        for c in pool:
            if c in board:
                continue
            gain = _board_strength(data, [x.api for x in board] + [c.api]) - cur
            if gain > best_gain:
                best, best_gain = c, gain
        if best is None:
            break
        board.append(best)
    return board


# --- your own comps --------------------------------------------------------

def _resolve_champ(data: GameData, name: str) -> str | None:
    from .fuzzy import best_match

    c = data.champ(name.strip())
    if c:
        return c.api
    m = best_match(name, [c.name for c in data.champions.values()], cutoff=80)
    return data.champ(m).api if m else None


def _resolve_item(data: GameData, name: str) -> str | None:
    from .fuzzy import best_match

    it = data.item(name.strip())
    if it:
        return it.api
    m = best_match(name, [i.name for i in data.items.values()], cutoff=80)
    return data.item(m).api if m else None


def parse_user_comps(text: str, data: GameData) -> tuple[list[Comp], list[str]]:
    comps, problems = [], []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            problems.append(f"line {n}: needs 'Name: units'")
            continue
        name, rest = line.split(":", 1)
        parts = [p.strip() for p in rest.split("|")]
        units, carry, citems = [], None, []
        for u in parts[0].split(","):
            if not u.strip():
                continue
            api = _resolve_champ(data, u)
            (units.append(api) if api else problems.append(f"line {n}: unknown unit '{u.strip()}'"))
        for p in parts[1:]:
            key, _, val = p.partition(":")
            key = key.strip().lower()
            if key == "carry":
                carry = _resolve_champ(data, val)
                if carry and carry not in units:
                    units.append(carry)
            elif key == "items":
                for i in val.split(","):
                    if i.strip():
                        api = _resolve_item(data, i)
                        (citems.append(api) if api else problems.append(f"line {n}: unknown item '{i.strip()}'"))
        if units:
            comps.append(_fill_items(Comp(name.strip(), units, carry, citems, source="yours"), data))
    return comps, problems


def load_all(data: GameData) -> tuple[list[Comp], list[str]]:
    problems: list[str] = []
    user: list[Comp] = []
    if USER_COMPS_FILE.exists():
        user, problems = parse_user_comps(USER_COMPS_FILE.read_text(encoding="utf-8"), data)
    return user + auto_comps(data), problems
