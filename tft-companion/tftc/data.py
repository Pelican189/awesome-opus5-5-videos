"""Game data for the current TFT set, from Community Dragon.

Community Dragon (raw.communitydragon.org) publishes the game's own data
files as JSON. We download the TFT file once, cache it next to the app and
pick out the current set's champions, traits and items.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

CDRAGON_URL = "https://raw.communitydragon.org/latest/cdragon/tft/en_us.json"
ASSET_BASE = "https://raw.communitydragon.org/latest/game/"
CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"
CACHE_FILE = CACHE_DIR / "cdragon_tft_en_us.json"
CACHE_MAX_AGE = 12 * 3600  # refresh twice a day; patches land every 2 weeks

# The ten basic components. Their apiNames have been stable for many sets.
COMPONENTS = [
    "TFT_Item_BFSword",
    "TFT_Item_RecurveBow",
    "TFT_Item_NeedlesslyLargeRod",
    "TFT_Item_TearOfTheGoddess",
    "TFT_Item_ChainVest",
    "TFT_Item_NegatronCloak",
    "TFT_Item_GiantsBelt",
    "TFT_Item_SparringGloves",
    "TFT_Item_Spatula",
    "TFT_Item_FryingPan",
]

# Words in an item apiName that mark special, non-craftable variants.
_EXCLUDE_ITEM = re.compile(
    r"Radiant|Ornn|Artifact|Debug|Tutorial|Consumable|Grant|Shimmerscale|"
    r"Mod$|_Hex|Hexcore|Support|Blank|Dummy|Corrupted|Augment",
    re.I,
)


def asset_url(path: str | None) -> str | None:
    """Turn a game asset path (…/foo.tex) into a PNG URL on Community Dragon."""
    if not path:
        return None
    p = path.lower()
    p = re.sub(r"\.(tex|dds)$", ".png", p)
    return ASSET_BASE + p


@dataclass
class Trait:
    api: str
    name: str
    breakpoints: list[int]
    desc: str = ""
    icon: str | None = None

    @property
    def unique(self) -> bool:
        return self.breakpoints == [1]

    def next_breakpoint(self, count: int) -> int | None:
        for b in self.breakpoints:
            if b > count:
                return b
        return None

    def active_breakpoint(self, count: int) -> int | None:
        active = [b for b in self.breakpoints if b <= count]
        return active[-1] if active else None


@dataclass
class Champion:
    api: str
    name: str
    cost: int
    traits: list[str]
    role: str = ""
    icon: str | None = None

    @property
    def is_carry(self) -> bool:
        r = self.role.lower()
        return "carry" in r or "caster" in r or "marksman" in r or "reaper" in r

    @property
    def damage_type(self) -> str:
        """'AP', 'AD' or '' (unknown), taken from the role string."""
        r = self.role.upper()
        if r.startswith("AP"):
            return "AP"
        if r.startswith("AD"):
            return "AD"
        return ""

    @property
    def is_tank(self) -> bool:
        r = self.role.lower()
        return "tank" in r or "fighter" in r


@dataclass
class Item:
    api: str
    name: str
    components: list[str] = field(default_factory=list)  # apiNames, 0 or 2
    desc: str = ""
    icon: str | None = None
    tags: list[str] = field(default_factory=list)

    @property
    def is_component(self) -> bool:
        return self.api in COMPONENTS


class GameData:
    """Champions, traits and items of one TFT set."""

    def __init__(self, set_number, set_name, champions, traits, items):
        self.set_number = set_number
        self.set_name = set_name
        self.champions: dict[str, Champion] = {c.api: c for c in champions}
        self.traits: dict[str, Trait] = {t.name: t for t in traits}
        self.items: dict[str, Item] = {i.api: i for i in items}
        self.by_name = {c.name.lower(): c for c in champions}
        self.item_by_name = {i.name.lower(): i for i in items}

    # --- lookups -----------------------------------------------------------
    def champ(self, key: str) -> Champion | None:
        if key in self.champions:
            return self.champions[key]
        return self.by_name.get(key.lower())

    def item(self, key: str) -> Item | None:
        if key in self.items:
            return self.items[key]
        return self.item_by_name.get(key.lower())

    @property
    def components(self) -> list[Item]:
        return [self.items[a] for a in COMPONENTS if a in self.items]

    @property
    def completed(self) -> list[Item]:
        return [i for i in self.items.values() if len(i.components) == 2]

    def recipe(self, a: str, b: str) -> Item | None:
        pair = sorted([a, b])
        for it in self.completed:
            if sorted(it.components) == pair:
                return it
        return None

    def trait_counts(self, champ_apis) -> dict[str, int]:
        """Trait counts for a board (each distinct champion counts once)."""
        counts: dict[str, int] = {}
        for api in set(champ_apis):
            c = self.champions.get(api)
            if not c:
                continue
            for t in c.traits:
                counts[t] = counts.get(t, 0) + 1
        return counts

    def to_json(self) -> dict:
        return {
            "set": {"number": self.set_number, "name": self.set_name},
            "champions": [
                {"api": c.api, "name": c.name, "cost": c.cost, "traits": c.traits,
                 "role": c.role, "icon": c.icon}
                for c in sorted(self.champions.values(), key=lambda c: (c.cost, c.name))
            ],
            "traits": [
                {"name": t.name, "breakpoints": t.breakpoints, "icon": t.icon}
                for t in sorted(self.traits.values(), key=lambda t: t.name)
            ],
            "items": [
                {"api": i.api, "name": i.name, "components": i.components, "icon": i.icon}
                for i in self.items.values()
            ],
        }


# --- loading ---------------------------------------------------------------

def download(force: bool = False) -> dict:
    """Return the Community Dragon TFT JSON, from cache when it is fresh."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    fresh = CACHE_FILE.exists() and time.time() - CACHE_FILE.stat().st_mtime < CACHE_MAX_AGE
    if fresh and not force:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    import requests

    try:
        r = requests.get(CDRAGON_URL, timeout=60)
        r.raise_for_status()
        raw = r.json()
    except Exception:
        if CACHE_FILE.exists():  # offline: an old copy beats nothing
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        raise
    CACHE_FILE.write_text(json.dumps(raw), encoding="utf-8")
    return raw


def _role_share(entry: dict) -> float:
    champs = [c for c in entry.get("champions", []) if c.get("traits")]
    return sum(1 for c in champs if c.get("role")) / len(champs) if champs else 0.0


def _pick_set(raw: dict, set_number: int | None):
    """Choose the live set: the newest standard set (no Pairs/Turbo/PvE/event
    variants). The data file often ships the NEXT set before it goes live, with
    most champion roles still blank, so a set needs roles filled in to count."""
    entries = raw.get("setData") or []
    if not entries and raw.get("sets"):
        entries = [dict(v, number=int(k)) for k, v in raw["sets"].items()]
    std = [e for e in entries if re.fullmatch(r"TFTSet\d+(_Stage2)?", e.get("mutator", ""))]
    pool = std or entries
    if set_number is not None:
        chosen = [e for e in pool if int(e.get("number", -1)) == int(set_number)]
        if chosen:
            return max(chosen, key=lambda e: e.get("mutator", ""))
    ready = [e for e in pool if _role_share(e) >= 0.6] or pool
    # For a mid-set update (e.g. TFTSet7_Stage2) prefer the later stage.
    return max(ready, key=lambda e: (int(e.get("number", 0)), e.get("mutator", "")))


def parse(raw: dict, set_number: int | None = None) -> GameData:
    s = _pick_set(raw, set_number)
    num = int(s.get("number", 0))
    set_prefix = f"TFT{num}_"

    traits = []
    for t in s.get("traits", []):
        bps = sorted({int(e.get("minUnits") or 0) for e in t.get("effects", []) if e.get("minUnits")})
        if not bps:
            continue
        traits.append(Trait(api=t.get("apiName", ""), name=t["name"], breakpoints=bps,
                            desc=re.sub(r"<[^>]+>", "", t.get("desc", "") or ""),
                            icon=asset_url(t.get("icon"))))
    trait_names = {t.name for t in traits}

    champs = []
    seen = set()
    for c in s.get("champions", []):
        if "(" in (c.get("name") or ""):
            continue  # variants like "Lux (Solar)" share the base unit's shop card
        tr = [x for x in (c.get("traits") or []) if x in trait_names]
        cost = int(c.get("cost") or 0)
        name = c.get("name") or ""
        if not tr or not (1 <= cost <= 6) or not name or name in seen:
            continue  # summons, training dummies, event units
        seen.add(name)
        champs.append(Champion(api=c["apiName"], name=name, cost=cost, traits=tr,
                               role=c.get("role") or "",
                               icon=asset_url(c.get("squareIcon") or c.get("tileIcon") or c.get("icon"))))

    allowed_items = set(s.get("items") or [])  # newer exports list the set's items
    items: dict[str, Item] = {}
    by_recipe: dict[tuple, Item] = {}
    for it in raw.get("items", []):
        api = it.get("apiName") or ""
        name = (it.get("name") or "").strip()
        if not api or not name or "@" in name or "tft_item_name" in name.lower():
            continue
        comp = [x for x in (it.get("composition") or []) if x]
        if api in COMPONENTS:
            items[api] = Item(api, name, [], it.get("desc", ""), asset_url(it.get("icon")), it.get("tags") or [])
            continue
        if len(comp) != 2 or not all(x in COMPONENTS for x in comp):
            continue
        if _EXCLUDE_ITEM.search(api):
            continue
        is_standard = api.startswith("TFT_Item_")
        is_set_item = api.startswith(set_prefix)  # e.g. this set's emblems
        if not (is_standard or is_set_item):
            continue
        if allowed_items and api not in allowed_items:
            continue
        item = Item(api, name, comp, re.sub(r"<[^>]+>", "", it.get("desc", "") or ""),
                    asset_url(it.get("icon")), it.get("tags") or [])
        key = tuple(sorted(comp))
        prev = by_recipe.get(key)
        # Several items can share a recipe across sets: prefer this set's own version.
        if prev is None or (is_set_item and not prev.api.startswith(set_prefix)):
            by_recipe[key] = item
    for it in by_recipe.values():
        items[it.api] = it

    return GameData(num, f"Set {num}", champs, traits, list(items.values()))


def load(force: bool = False, set_number: int | None = None) -> GameData:
    return parse(download(force), set_number)
