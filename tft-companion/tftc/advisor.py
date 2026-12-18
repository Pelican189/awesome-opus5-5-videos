"""Turns the game state into advice: what to do now, which comp, which items.

The rules here are the standard ones good players follow (interest
thresholds, level timings, roll-down points, item slamming). They are
starting points, not hard laws; every tip says why.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .data import GameData
from .comps import Comp
from . import items as itemlogic

# Standard leveling for a "fast 8" game: (stage, round) -> level you want.
LEVEL_TIMINGS = [((2, 1), 4), ((2, 5), 5), ((3, 2), 6), ((4, 1), 7), ((4, 2), 8), ((5, 1), 8), ((5, 2), 9)]

# Shop odds per level for 1- to 5-costs (%). Riot tweaks these some sets.
SHOP_ODDS = {
    1: (100, 0, 0, 0, 0), 2: (100, 0, 0, 0, 0), 3: (75, 25, 0, 0, 0), 4: (55, 30, 15, 0, 0),
    5: (45, 33, 20, 2, 0), 6: (30, 40, 25, 5, 0), 7: (19, 30, 40, 10, 1), 8: (18, 25, 32, 22, 3),
    9: (15, 20, 25, 30, 10), 10: (5, 10, 20, 40, 25),
}

# Where to roll for a carry of each cost.
ROLL_LEVEL = {1: 5, 2: 6, 3: 7, 4: 8, 5: 9, 6: 9}

AUGMENT_ROUNDS = {(2, 1), (3, 2), (4, 2)}


@dataclass
class GameState:
    stage: str | None = None              # "3-2"
    gold: int | None = None
    level: int | None = None
    xp: tuple[int, int] | None = None     # (have, need)
    hp: int | None = None
    shop: list[str | None] = field(default_factory=list)        # champion apiNames
    traits: dict[str, int] = field(default_factory=dict)        # read from the trait panel
    bench_items: list[str] = field(default_factory=list)        # item apiNames on the item bench
    board: list[str] = field(default_factory=list)              # champion apiNames you own
    locked_comp: str | None = None

    @property
    def stage_tuple(self) -> tuple[int, int] | None:
        if not self.stage or "-" not in self.stage:
            return None
        try:
            a, b = self.stage.split("-", 1)
            return int(a), int(b)
        except ValueError:
            return None


def _tip(prio: int, kind: str, text: str, why: str = "") -> dict:
    return {"priority": prio, "kind": kind, "text": text, "why": why}


class Advisor:
    def __init__(self, data: GameData, comps: list[Comp]):
        self.data = data
        self.comps = comps
        self._target: str | None = None  # sticky comp choice between ticks
        self._target_score = 0.0

    # --- comps ---------------------------------------------------------------
    def current_traits(self, st: GameState) -> dict[str, int]:
        if st.board:
            return self.data.trait_counts(st.board)
        return dict(st.traits)

    def score_comp(self, comp: Comp, st: GameState) -> tuple[float, dict]:
        d = self.data
        owned = set(st.board)
        units = comp.units
        have = [u for u in units if u in owned]
        unit_part = sum(d.champions[u].cost for u in have if u in d.champions)
        unit_total = sum(d.champions[u].cost for u in units if u in d.champions) or 1

        traits_now = self.current_traits(st)
        target = comp.target_traits(d)
        trait_part = sum(min(traits_now.get(t, 0), bp) / bp for t, bp in target.items())
        trait_total = len(target) or 1

        comps_held = [i for i in st.bench_items if d.items.get(i) and d.items[i].is_component]
        wanted = comp.carry_items + comp.tank_items
        need = itemlogic.missing_components(d, comps_held, wanted)
        need_total = sum(len(d.items[i].components) for i in wanted if i in d.items) or 1
        item_part = 1 - sum(need.values()) / need_total
        finished = [i for i in st.bench_items if i in wanted]

        shop_hits = [s for s in st.shop if s and s in units]

        score = (
            45 * unit_part / unit_total
            + 30 * trait_part / trait_total
            + 15 * item_part
            + 5 * min(len(finished), 2) / 2
            + 5 * min(len(shop_hits), 2) / 2
        )
        detail = {
            "have": [d.champions[u].name for u in have if u in d.champions],
            "missing": [d.champions[u].name for u in units if u not in owned and u in d.champions],
            "in_shop": [d.champions[u].name for u in shop_hits],
        }
        return round(score, 1), detail

    def rank_comps(self, st: GameState):
        ranked = []
        for c in self.comps:
            s, detail = self.score_comp(c, st)
            ranked.append((s, c, detail))
        ranked.sort(key=lambda x: (-x[0], x[1].source != "yours", x[1].name))
        return ranked

    # --- main ------------------------------------------------------------------
    def advise(self, st: GameState) -> dict:
        d = self.data
        tips: list[dict] = []
        stage = st.stage_tuple
        ranked = self.rank_comps(st)

        # Target comp: locked by you, else sticky unless something is clearly better.
        target = None
        if st.locked_comp:
            target = next((r for r in ranked if r[1].name == st.locked_comp), None)
        if target is None and ranked:
            # Stick with last tick's comp unless another is clearly (8+ points) better.
            prev = next((r for r in ranked if r[1].name == self._target), None)
            target = prev if prev and ranked[0][0] - prev[0] < 8 else ranked[0]
        pivot = None
        if target:
            old = next((r for r in ranked if r[1].name == self._target), None)
            # Only call it a pivot once you'd invested in the old comp (not while the board is empty).
            if old and old[1].name != target[1].name and self._target_score >= 15 and stage and stage <= (4, 2):
                keep = sorted(set(target[1].units) & set(old[1].units)) if old else []
                pivot = {
                    "from": self._target, "to": target[1].name,
                    "keep": [d.champions[u].name for u in keep if u in d.champions],
                    "text": f"Pivot: {target[1].name} now fits your board and items better than {self._target}.",
                }
            self._target = target[1].name
            self._target_score = target[0]
        tcomp: Comp | None = target[1] if target else None

        # --- economy and leveling ------------------------------------------------
        gold, level = st.gold, st.level
        if gold is not None:
            interest = min(gold // 10, 5)
            nxt = (gold // 10 + 1) * 10
            carry = d.champions.get(tcomp.carry) if tcomp and tcomp.carry else None
            roll_lvl = ROLL_LEVEL.get(carry.cost, 8) if carry else 8
            reroll = carry is not None and carry.cost <= 3

            if level is not None and stage:
                want = 0
                for (s, lvl) in LEVEL_TIMINGS:
                    if stage >= s:
                        want = lvl
                if reroll:
                    want = min(want, roll_lvl) if stage < (4, 1) else max(min(want, roll_lvl + 1), roll_lvl)
                cost_to_level = None
                if st.xp and st.xp[1] > st.xp[0]:
                    cost_to_level = math.ceil((st.xp[1] - st.xp[0]) / 4) * 4
                if level < want:
                    if cost_to_level is not None and gold >= cost_to_level:
                        tips.append(_tip(1, "level", f"Level to {level + 1} now ({cost_to_level}g).",
                                         f"Standard timing is level {want} at stage {st.stage}."))
                    elif cost_to_level is not None:
                        tips.append(_tip(3, "level", f"You're behind on levels: aim for level {want}.",
                                         f"Need {cost_to_level}g to level; you have {gold}g."))
                    else:
                        tips.append(_tip(2, "level", f"Aim for level {want} around stage {st.stage}.",
                                         "Standard leveling timings."))

            rolling_window = stage is not None and level is not None and level >= roll_lvl and (
                (reroll and stage >= (3, 1)) or (not reroll and stage >= (4, 1)))
            low_hp = st.hp is not None and st.hp <= 40

            if low_hp and stage and stage >= (3, 2) and gold >= 10:
                tips.append(_tip(1, "roll", f"HP is {st.hp}: roll now to stabilize, even below 50g.",
                                 "Losing streaks at low HP end games; spend to strengthen the board."))
            elif rolling_window and reroll and gold > 50:
                tips.append(_tip(1, "roll", f"Slow roll: roll with gold above 50 ({gold - 50}g to spend).",
                                 f"Your carry {carry.name} costs {carry.cost}; hunt 3-stars at level {roll_lvl} while keeping interest."))
            elif rolling_window and not reroll and stage in ((4, 1), (4, 2)) and gold >= 30:
                tips.append(_tip(1, "roll", f"Roll down at level {level} for your {carry.name if carry else 'carry'} and upgrades.",
                                 "Stage 4 roll-down: best odds for 4-costs before the lobby gets stronger."))
            elif gold > 50 and stage and stage >= (3, 2):
                extra = gold - 50
                tips.append(_tip(2, "spend", f"You're over 50g: spend the extra {extra}g (level or roll).",
                                 "Interest caps at 5g at 50g; gold above that does nothing sitting there."))
            elif gold < 50 and nxt - gold <= 3 and not rolling_window:
                tips.append(_tip(3, "econ", f"Hold: {nxt - gold}g more gives +1 interest ({interest}→{interest + 1}g).",
                                 "Interest is 1g per 10g banked, up to 5g."))

            if level and level in SHOP_ODDS and carry:
                odds = SHOP_ODDS[level][min(carry.cost, 5) - 1]
                if odds == 0:
                    tips.append(_tip(3, "odds", f"Don't roll for {carry.name} yet: 0% {carry.cost}-cost odds at level {level}.",
                                     f"{carry.cost}-costs start appearing at a higher level."))

        if stage in AUGMENT_ROUNDS:
            tips.append(_tip(2, "augment", "Augment round: take what fits your items and comp direction.",
                             "Combat augments when your board is weak, econ ones when you're winning or have high HP."))
        if stage and stage[1] == 4:
            want_comp = None
            if tcomp:
                comps_held = [i for i in st.bench_items if d.items.get(i) and d.items[i].is_component]
                need = itemlogic.missing_components(d, comps_held, tcomp.carry_items + tcomp.tank_items)
                if need:
                    want_comp = max(need, key=need.get)
            if want_comp:
                tips.append(_tip(2, "carousel", f"Carousel: grab {d.items[want_comp].name} if you can.",
                                 f"It finishes an item for {tcomp.name}."))

        # --- items -----------------------------------------------------------------
        comps_held = [i for i in st.bench_items if d.items.get(i) and d.items[i].is_component]
        item_out = {"components": [d.items[c].name for c in comps_held], "build_now": [], "hold": [], "want": []}
        if tcomp and comps_held:
            carry = d.champions.get(tcomp.carry) if tcomp.carry else None
            tank = d.champions.get(tcomp.tank) if tcomp.tank else None
            wanted = tcomp.carry_items + tcomp.tank_items
            built, left = itemlogic.plan_builds(d, comps_held, wanted)
            for it in built:
                holder = carry if it.api in tcomp.carry_items else tank
                item_out["build_now"].append({
                    "item": it.name, "icon": it.icon,
                    "from": [d.items[c].name for c in it.components],
                    "for": holder.name if holder else None,
                    "why": "Best-in-slot for your comp.",
                })
            early = stage is not None and stage <= (3, 2)
            if early and len(left) >= 2 and not built:
                # Slam the strongest flexible item: it wins early rounds and saves HP.
                options = itemlogic.craftable(d, left)
                if options:
                    best = max(options, key=lambda o: max(itemlogic.item_score(o[0], p, d) for p in ("ad", "ap", "tank")))
                    it = best[0]
                    prof = max(("ad", "ap", "tank"), key=lambda p: itemlogic.item_score(it, p, d))
                    item_out["build_now"].append({
                        "item": it.name, "icon": it.icon, "from": [d.items[c].name for c in best[1]],
                        "for": f"any {itemlogic.PROFILE_LABEL[prof]}",
                        "why": "Early slam: a finished item now saves HP; you'll find more components.",
                    })
                    left = list(left)
                    for c in best[1]:
                        left.remove(c)
            need = itemlogic.missing_components(d, comps_held, wanted)
            for c in left:
                item_out["hold"].append({"component": d.items[c].name,
                                         "why": "Part of a best-in-slot item you haven't finished." if c in need or any(c in d.items[w].components for w in wanted if w in d.items) else "Spare: fine to slam later."})
            item_out["want"] = [{"component": d.items[c].name, "count": n} for c, n in sorted(need.items(), key=lambda x: -x[1])]
            for b in item_out["build_now"][:2]:
                tips.append(_tip(2, "item", f"Build {b['item']} ({' + '.join(b['from'])})" + (f" → {b['for']}" if b["for"] else ""), b["why"]))

        # --- shop --------------------------------------------------------------------
        shop_out = []
        owned = set(st.board)
        top_units = set()
        for s, c, _ in ranked[:3]:
            top_units |= set(c.units)
        traits_now = self.current_traits(st)
        for api in st.shop:
            if not api or api not in d.champions:
                shop_out.append(None)
                continue
            ch = d.champions[api]
            late = stage is not None and stage >= (4, 1)
            verdict, why = "skip", "Not in your comp."
            if tcomp and api in tcomp.units:
                verdict, why = "buy", "In your comp."
            elif api in owned and not (late and ch.cost <= 2):
                verdict, why = "buy", "You own one: copies make it 2-star."
            elif api in top_units:
                verdict, why = "maybe", "Fits a comp you could pivot to."
            elif stage and stage < (3, 1) and any(traits_now.get(t, 0) >= 1 for t in ch.traits):
                verdict, why = "maybe", "Early game: adds to a trait you have."
            if verdict != "skip" and st.gold is not None and st.gold < ch.cost:
                why += " Not enough gold."
            shop_out.append({"name": ch.name, "cost": ch.cost, "icon": ch.icon, "buy": verdict == "buy",
                             "verdict": verdict, "why": why})
        buys = list(dict.fromkeys(s["name"] for s in shop_out if s and s["buy"]))
        if buys:
            tips.append(_tip(1, "shop", "Buy: " + ", ".join(buys), "These fit your comp or upgrade units you own."))

        # --- traits ------------------------------------------------------------------
        trait_out = []
        for t, n in sorted(traits_now.items(), key=lambda x: -x[1]):
            tr = d.traits.get(t)
            if not tr:
                continue
            trait_out.append({"name": t, "count": n, "active": tr.active_breakpoint(n),
                              "next": tr.next_breakpoint(n), "icon": tr.icon})
            nb = tr.next_breakpoint(n)
            if nb and nb - n == 1 and tcomp and t in tcomp.target_traits(d) and sum(x["kind"] == "trait" for x in tips) < 2:
                tips.append(_tip(3, "trait", f"One more {t} activates {t} {nb}.", "Look for it in shop."))

        if pivot:
            tips.insert(0, _tip(0, "pivot", pivot["text"], ("Keep: " + ", ".join(pivot["keep"])) if pivot["keep"] else "Little overlap: sell into the new comp gradually."))

        tips.sort(key=lambda t: t["priority"])
        return {
            "status": {
                "stage": st.stage, "gold": st.gold, "level": st.level, "hp": st.hp,
                "xp": list(st.xp) if st.xp else None,
                "interest": min((st.gold or 0) // 10, 5) if st.gold is not None else None,
                "odds": SHOP_ODDS.get(st.level) if st.level else None,
            },
            "tips": tips[:8],
            "target": tcomp.to_json(d) | {"score": target[0], **target[2]} if tcomp else None,
            "comps": [c.to_json(d) | {"score": s, **detail} for s, c, detail in ranked[:5]],
            "items": item_out,
            "shop": shop_out,
            "traits": trait_out,
            "pivot": pivot,
        }
