"""A fake game that plays itself, so you can try the app without TFT open."""
from __future__ import annotations

import random

from .advisor import SHOP_ODDS
from .data import GameData, COMPONENTS

STAGES = ["1-3", "1-4", "2-1", "2-2", "2-3", "2-5", "2-6", "3-1", "3-2", "3-3", "3-5",
          "3-6", "4-1", "4-2", "4-3", "4-5", "5-1", "5-2", "5-3"]
LEVELS = {"1-3": 3, "2-1": 4, "2-5": 5, "3-2": 6, "4-1": 7, "4-2": 8, "5-2": 9}


class DemoSource:
    is_demo = True
    engine_name = "demo"

    def __init__(self, gd: GameData, seed: int = 7, ticks_per_round: int = 4):
        self.d = gd
        self.rng = random.Random(seed)
        self.tpr = ticks_per_round
        self.t = 0
        self.gold = 4
        self.level = 3
        self.board: list[str] = []
        self.items: list[str] = []
        self.shop: list[str | None] = self._roll()

    def _roll(self):
        odds = SHOP_ODDS.get(self.level, SHOP_ODDS[3])
        by_cost = {}
        for c in self.d.champions.values():
            by_cost.setdefault(c.cost, []).append(c.api)
        out = []
        for _ in range(5):
            cost = self.rng.choices(range(1, 6), weights=odds)[0]
            while cost not in by_cost and cost > 1:
                cost -= 1
            out.append(self.rng.choice(by_cost.get(cost) or list(self.d.champions)))
        return out

    def tick(self):
        self.t += 1
        i = min(self.t // self.tpr, len(STAGES) - 1)
        stage = STAGES[i]
        self.level = max(self.level, LEVELS.get(stage, self.level))
        phase = self.t % self.tpr
        if phase == 0:  # new round: income, new shop, maybe an item drop
            self.gold = min(80, self.gold + 5 + min(self.gold // 10, 5))
            self.shop = self._roll()
            if self.rng.random() < 0.45 and len(self.items) < 6:
                self.items.append(self.rng.choice(COMPONENTS[:8]))
        elif phase == 2:  # buy something cheap
            for k, api in enumerate(self.shop):
                c = self.d.champions.get(api) if api else None
                if c and c.cost <= self.gold - 10 and self.rng.random() < 0.5:
                    self.shop[k] = None
                    self.gold -= c.cost
                    if api not in self.board and len(self.board) < self.level:
                        self.board.append(api)
                    break
        read = {
            "stage": stage, "gold": self.gold, "level": self.level,
            "xp": (self.rng.randrange(0, 20, 2), 20) if self.level < 9 else None,
            "shop": list(self.shop),
            "traits": self.d.trait_counts(self.board),
            "bench_items": [x for x in self.items if x in self.d.items],
        }
        return None, read, {"text": {}}
