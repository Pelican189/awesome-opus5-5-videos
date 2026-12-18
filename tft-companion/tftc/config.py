"""Settings, including where on screen each thing is.

Regions are fractions of the captured screen: (x, y, width, height), each
0..1, so they work at any resolution with the same aspect ratio. The
defaults are rough guesses for a 16:9 screen. Run `python -m tftc.calibrate`
once to mark them on a screenshot of your own game.
"""
from __future__ import annotations

import json
from pathlib import Path

CONFIG_FILE = Path(__file__).resolve().parent.parent / "config.json"

DEFAULT_REGIONS = {
    # what              x      y      w      h
    "stage":         [0.395, 0.000, 0.060, 0.035],   # "3-2" at the top
    "gold":          [0.445, 0.812, 0.045, 0.035],   # gold above the shop
    "level":         [0.155, 0.812, 0.060, 0.035],   # "Lvl. 6"
    "xp":            [0.215, 0.812, 0.050, 0.035],   # "10/20"
    "shop_names":    [0.250, 0.955, 0.505, 0.040],   # the row of 5 champion names in the shop
    "traits":        [0.000, 0.180, 0.140, 0.520],   # trait tracker on the left
    "item_bench":    [0.000, 0.350, 0.170, 0.400],   # item bench, left of the board
}

REGION_HELP = {
    "stage": "the stage number at the top (e.g. 3-2)",
    "gold": "your gold number above the shop",
    "level": "the 'Lvl. 6' text left of the shop",
    "xp": "the XP numbers (e.g. 10/20) next to the level",
    "shop_names": "the row of champion NAMES across all 5 shop cards (just the name strip)",
    "traits": "the whole trait tracker on the left side",
    "item_bench": "the area where your items sit before you give them out",
}

DEFAULTS = {
    "monitor": 1,              # mss monitor number: 1 = primary screen
    "interval": 1.5,           # seconds between reads
    "port": 5757,
    "lan": False,              # True: also reachable from your phone on the same Wi-Fi
    "item_icon_px": 0.026,     # item icon size as a fraction of screen width
    "item_match_threshold": 0.72,
    "set_number": None,        # None = newest set
    "regions": DEFAULT_REGIONS,
}


def load() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if CONFIG_FILE.exists():
        user = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        regions = {**cfg["regions"], **user.get("regions", {})}
        cfg.update(user)
        cfg["regions"] = regions
    return cfg


def save(cfg: dict) -> None:
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
