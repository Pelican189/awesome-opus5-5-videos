"""Reads the game from a screenshot: stage, gold, level, XP, shop, traits, items."""
from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np

from .data import GameData, CACHE_DIR, COMPONENTS
from .fuzzy import best_match
from .ocr import Word, text_of

ICON_DIR = CACHE_DIR / "icons"

# Characters OCR often confuses with digits.
_DIGIT_FIX = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "l": "1", "I": "1", "|": "1",
                            "i": "1", "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "g": "9"})


# --- text parsers (pure, unit-tested) ------------------------------------------

def _digits(text: str) -> str:
    """Fix look-alike letters, but only inside tokens that are mostly digits
    ("5O" -> "50", "4l" -> "41"; "Gold" stays a word)."""
    out = []
    for tok in re.split(r"(\s+|[-–—/:])", text):
        n_dig = sum(ch.isdigit() for ch in tok)
        if tok and n_dig and n_dig * 2 >= len(tok.strip()):
            tok = tok.translate(_DIGIT_FIX)
        elif tok and len(tok) == 1 and tok in "lI|O":
            tok = tok.translate(_DIGIT_FIX)  # a lone 'l' or 'O' between separators is a digit
        out.append(tok)
    return "".join(out)


def parse_stage(text: str) -> str | None:
    t = _digits(text)
    m = re.search(r"(\d)\s*[-–—_.~]\s*(\d)", t)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return f"{a}-{b}" if 1 <= a <= 9 and 1 <= b <= 7 else None


def parse_int(text: str, lo: int = 0, hi: int = 999) -> int | None:
    t = _digits(text)
    nums = re.findall(r"\d+", t)
    if not nums:
        return None
    n = int(max(nums, key=len))
    return n if lo <= n <= hi else None


def parse_level(text: str) -> int | None:
    t = _digits(text)
    nums = re.findall(r"\d+", t)
    for n in reversed(nums):
        if 1 <= int(n) <= 10:
            return int(n)
    return None


def parse_xp(text: str) -> tuple[int, int] | None:
    t = _digits(text)
    m = re.search(r"(\d+)\s*/\s*(\d+)", t)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return (a, b) if 0 <= a < b <= 200 else None


def parse_traits(words: list[Word], trait_names: list[str]) -> dict[str, int]:
    """Find trait names and the unit count shown left of each name.

    The tracker shows: [icon] 3  Sorcerer
                              2 > 4 > 6
    so the count is the number on the same row, left of the name.
    """
    out: dict[str, int] = {}
    nums = [w for w in words if re.fullmatch(r"\d{1,2}", _digits(w.text))]
    for w in words:
        if len(w.text) < 3 or w.text.isdigit():
            continue
        name = best_match(w.text, trait_names, cutoff=82)
        if not name or name in out:
            continue
        row = [n for n in nums if abs(n.cy - w.cy) < max(w.h, n.h) * 0.8 and n.x < w.x]
        if row:
            n = max(row, key=lambda n: n.x)  # nearest number to the left
            out[name] = int(_digits(n.text))
    # Two-word trait names ("Star Guardian"): try joined neighbours too.
    for a, b in zip(words, words[1:]):
        if abs(a.cy - b.cy) < a.h * 0.6:
            name = best_match(f"{a.text} {b.text}", trait_names, cutoff=88)
            if name and " " in name and name not in out:
                row = [n for n in nums if abs(n.cy - a.cy) < a.h * 0.8 and n.x < a.x]
                if row:
                    out[name] = int(_digits(max(row, key=lambda n: n.x).text))
    return out


def match_shop_name(text: str, champ_names: list[str]) -> str | None:
    text = re.sub(r"[^A-Za-z' .&-]", " ", text).strip()
    if len(text) < 2:
        return None
    return best_match(text, champ_names, cutoff=80)


# --- regions ---------------------------------------------------------------------

def crop(img: np.ndarray, frac) -> np.ndarray:
    h, w = img.shape[:2]
    x, y, cw, ch = frac
    x0, y0 = int(x * w), int(y * h)
    x1, y1 = int((x + cw) * w), int((y + ch) * h)
    return img[max(0, y0):max(y0 + 1, y1), max(0, x0):max(x0 + 1, x1)]


# --- item icons ------------------------------------------------------------------

class ItemMatcher:
    """Finds item icons by template matching against the game's own icons."""

    def __init__(self, data: GameData):
        self.templates: dict[str, np.ndarray] = {}
        ICON_DIR.mkdir(parents=True, exist_ok=True)
        wanted = [data.items[a] for a in COMPONENTS if a in data.items] + data.completed
        for it in wanted:
            img = self._icon(it.api, it.icon)
            if img is not None:
                self.templates[it.api] = img

    @staticmethod
    def _icon(api: str, url: str | None):
        path = ICON_DIR / f"{api}.png"
        if not path.exists() and url:
            try:
                import requests

                r = requests.get(url, timeout=20)
                if r.ok:
                    path.write_bytes(r.content)
            except Exception:  # noqa: BLE001
                return None
        if not path.exists():
            return None
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        return img

    def find(self, region: np.ndarray, icon_px: int, threshold: float) -> list[tuple[str, float, tuple]]:
        if region.size == 0 or icon_px < 8:
            return []
        hits = []
        for api, tpl in self.templates.items():
            for scale in (0.92, 1.0, 1.08):
                s = max(8, int(icon_px * scale))
                t = cv2.resize(tpl, (s, s), interpolation=cv2.INTER_AREA)
                m = max(1, int(s * 0.15))
                t = t[m:s - m, m:s - m]  # inner part: skips the in-game frame
                if t.shape[0] >= region.shape[0] or t.shape[1] >= region.shape[1]:
                    continue
                res = cv2.matchTemplate(region, t, cv2.TM_CCOEFF_NORMED)
                ys, xs = np.where(res >= threshold)
                for y, x in zip(ys, xs):
                    hits.append((api, float(res[y, x]), (int(x), int(y), t.shape[1], t.shape[0])))
        # Non-maximum suppression: one item per spot.
        hits.sort(key=lambda h: -h[1])
        kept: list[tuple[str, float, tuple]] = []
        for h in hits:
            x, y, w, hh = h[2]
            if all(abs(x - k[2][0]) > w * 0.6 or abs(y - k[2][1]) > hh * 0.6 for k in kept):
                kept.append(h)
        return kept


# --- the reader ------------------------------------------------------------------

class Reader:
    def __init__(self, data: GameData, cfg: dict, ocr):
        self.data = data
        self.cfg = cfg
        self.ocr = ocr
        self.champ_names = [c.name for c in data.champions.values()]
        self.trait_names = list(data.traits)
        self.items = None  # built lazily: downloads icons the first time
        self.debug: dict = {}

    def _ocr(self, img, scale=3.0) -> list[Word]:
        if img.size == 0:
            return []
        try:
            return self.ocr.read(img, scale)
        except Exception as e:  # noqa: BLE001
            self.debug.setdefault("errors", []).append(str(e))
            return []

    def read(self, shot: np.ndarray) -> dict:
        R = self.cfg["regions"]
        self.debug = {"text": {}}
        out: dict = {}

        t = text_of(self._ocr(crop(shot, R["stage"])))
        self.debug["text"]["stage"] = t
        out["stage"] = parse_stage(t)

        t = text_of(self._ocr(crop(shot, R["gold"])))
        self.debug["text"]["gold"] = t
        out["gold"] = parse_int(t, 0, 300)

        t = text_of(self._ocr(crop(shot, R["level"])))
        self.debug["text"]["level"] = t
        out["level"] = parse_level(t)

        t = text_of(self._ocr(crop(shot, R["xp"])))
        self.debug["text"]["xp"] = t
        out["xp"] = parse_xp(t)

        shop_img = crop(shot, R["shop_names"])
        shop, raw = [], []
        w = shop_img.shape[1]
        for i in range(5):
            slot = shop_img[:, int(i * w / 5):int((i + 1) * w / 5)]
            t = text_of(self._ocr(slot, 2.5))
            raw.append(t)
            name = match_shop_name(t, self.champ_names)
            shop.append(self.data.champ(name).api if name else None)
        self.debug["text"]["shop"] = raw
        out["shop"] = shop

        words = self._ocr(crop(shot, R["traits"]), 2.0)
        self.debug["text"]["traits"] = text_of(words)
        out["traits"] = parse_traits(words, self.trait_names)

        if self.items is None:
            self.items = ItemMatcher(self.data)
        icon_px = int(self.cfg["item_icon_px"] * shot.shape[1])
        hits = self.items.find(crop(shot, R["item_bench"]), icon_px, self.cfg["item_match_threshold"])
        out["bench_items"] = [h[0] for h in hits]
        self.debug["text"]["item_bench"] = [f"{self.data.items[h[0]].name} ({h[1]:.2f})" for h in hits]
        return out


def annotate(shot: np.ndarray, cfg: dict, debug: dict) -> np.ndarray:
    """Screenshot with the regions drawn on, for checking calibration."""
    img = shot.copy()
    h, w = img.shape[:2]
    for name, (x, y, cw, ch) in cfg["regions"].items():
        p0, p1 = (int(x * w), int(y * h)), (int((x + cw) * w), int((y + ch) * h))
        cv2.rectangle(img, p0, p1, (0, 220, 255), 2)
        label = name
        txt = debug.get("text", {}).get(name)
        if txt:
            label += ": " + (" | ".join(txt) if isinstance(txt, list) else str(txt))[:60]
        cv2.putText(img, label, (p0[0] + 2, max(14, p0[1] - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
        cv2.putText(img, label, (p0[0] + 2, max(14, p0[1] - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 255), 1)
    return img
