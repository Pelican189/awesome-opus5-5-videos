"""Which completed items suit which kind of unit, and what to build now."""
from __future__ import annotations

from itertools import combinations

from .data import GameData, Item, Champion

# How much each component suits each kind of holder (0-3).
_COMPONENT_FIT = {
    "ad": {"TFT_Item_BFSword": 3, "TFT_Item_RecurveBow": 2.5, "TFT_Item_SparringGloves": 2,
           "TFT_Item_NegatronCloak": 0.5, "TFT_Item_TearOfTheGoddess": 0.5, "TFT_Item_ChainVest": 0.3,
           "TFT_Item_GiantsBelt": 0.3, "TFT_Item_NeedlesslyLargeRod": 0.3},
    "ap": {"TFT_Item_NeedlesslyLargeRod": 3, "TFT_Item_TearOfTheGoddess": 2.5, "TFT_Item_SparringGloves": 1.5,
           "TFT_Item_RecurveBow": 1, "TFT_Item_NegatronCloak": 0.5, "TFT_Item_GiantsBelt": 0.5,
           "TFT_Item_BFSword": 0.5, "TFT_Item_ChainVest": 0.3},
    "tank": {"TFT_Item_ChainVest": 3, "TFT_Item_NegatronCloak": 3, "TFT_Item_GiantsBelt": 3,
             "TFT_Item_TearOfTheGoddess": 0.5, "TFT_Item_SparringGloves": 0.5, "TFT_Item_BFSword": 0.3,
             "TFT_Item_NeedlesslyLargeRod": 0.3, "TFT_Item_RecurveBow": 0.3},
}

# Well-known items that are better than their components suggest for a role.
# apiNames have been stable for many sets; unknown ones just get no bonus.
_KNOWN = {
    "ad": {"TFT_Item_InfinityEdge", "TFT_Item_LastWhisper", "TFT_Item_MadredsBloodrazor",
           "TFT_Item_GuinsoosRageblade", "TFT_Item_Deathblade", "TFT_Item_Bloodthirster",
           "TFT_Item_RunaansHurricane", "TFT_Item_RapidFireCannon", "TFT_Item_PowerGauntlet",
           "TFT_Item_SteraksGage", "TFT_Item_TitansResolve"},
    "ap": {"TFT_Item_JeweledGauntlet", "TFT_Item_RabadonsDeathcap", "TFT_Item_ArchangelsStaff",
           "TFT_Item_BlueBuff", "TFT_Item_SpearOfShojin", "TFT_Item_Morellonomicon",
           "TFT_Item_HextechGunblade", "TFT_Item_StatikkShiv", "TFT_Item_Leviathan",
           "TFT_Item_GuinsoosRageblade"},
    "tank": {"TFT_Item_BrambleVest", "TFT_Item_GargoyleStoneplate", "TFT_Item_DragonsClaw",
             "TFT_Item_WarmogsArmor", "TFT_Item_Redemption", "TFT_Item_FrozenHeart",
             "TFT_Item_NightHarvester", "TFT_Item_Crownguard", "TFT_Item_AdaptiveHelm",
             "TFT_Item_SpectralGauntlet", "TFT_Item_IonicSpark", "TFT_Item_RedBuff"},
}

PROFILE_LABEL = {"ad": "attack-damage carry", "ap": "spell caster", "tank": "frontline"}


def profile_for(champ: Champion | None) -> str:
    if champ is None:
        return "ad"
    if champ.is_tank and not champ.is_carry:
        return "tank"
    return "ap" if champ.damage_type == "AP" else "ad"


def emblem_trait(item: Item, data: GameData) -> str | None:
    """'Sorcerer Emblem' -> 'Sorcerer' (only for this set's traits)."""
    if "Emblem" not in item.name and "Emblem" not in item.api:
        return None
    for t in data.traits:
        if item.name.lower().startswith(t.lower()):
            return t
    return None


def item_score(item: Item, profile: str, data: GameData, comp_traits: set[str] | None = None) -> float:
    if "TFT_Item_Spatula" in item.components or "TFT_Item_FryingPan" in item.components:
        t = emblem_trait(item, data)
        if t and comp_traits and t in comp_traits:
            return 7.0  # an emblem for a trait your comp plays: usually great
        return 1.0 if t else 2.0
    fit = _COMPONENT_FIT[profile]
    s = sum(fit.get(c, 0) for c in item.components)
    if item.api in _KNOWN[profile]:
        s += 3
    return s


def best_items(data: GameData, profile: str, comp_traits: set[str] | None = None,
               n: int = 3, exclude: set[str] | None = None) -> list[Item]:
    exclude = exclude or set()
    ranked = sorted(
        (i for i in data.completed if i.api not in exclude),
        key=lambda i: (-item_score(i, profile, data, comp_traits), i.name),
    )
    return ranked[:n]


def craftable(data: GameData, components: list[str]) -> list[tuple[Item, tuple[str, str]]]:
    """Every completed item you could make from the components you hold."""
    out, seen = [], set()
    for a, b in combinations(range(len(components)), 2):
        it = data.recipe(components[a], components[b])
        if it and it.api not in seen:
            seen.add(it.api)
            out.append((it, (components[a], components[b])))
    return out


def plan_builds(data: GameData, components: list[str], wanted: list[str]) -> tuple[list[Item], list[str]]:
    """Greedy: build as many `wanted` items (in priority order) as the
    components allow. Returns (items to build now, components left over)."""
    left = list(components)
    built = []
    for api in wanted:
        it = data.items.get(api)
        if not it or len(it.components) != 2:
            continue
        a, b = it.components
        tmp = list(left)
        if a in tmp:
            tmp.remove(a)
            if b in tmp:
                tmp.remove(b)
                left = tmp
                built.append(it)
    return built, left


def missing_components(data: GameData, components: list[str], wanted: list[str]) -> dict[str, int]:
    """Components still needed to finish the wanted items, with counts."""
    left = list(components)
    need: dict[str, int] = {}
    for api in wanted:
        it = data.items.get(api)
        if not it or len(it.components) != 2:
            continue
        for c in it.components:
            if c in left:
                left.remove(c)
            else:
                need[c] = need.get(c, 0) + 1
    return need
