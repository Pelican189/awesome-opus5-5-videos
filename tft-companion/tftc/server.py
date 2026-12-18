"""The companion app: reads the screen in the background and serves the
advice page at http://localhost:5757 (open it on your second monitor)."""
from __future__ import annotations

import argparse
import json
import threading
import time
import traceback
from pathlib import Path

import cv2
from flask import Flask, jsonify, request, send_from_directory, Response

from . import config as cfgmod
from . import data as datamod
from . import comps as compmod
from .advisor import Advisor, GameState
from .data import CACHE_DIR

WEB = Path(__file__).resolve().parent / "web"
MANUAL_FILE = CACHE_DIR / "manual.json"


class Companion:
    def __init__(self, gd, cfg, source):
        self.data = gd
        self.cfg = cfg
        self.source = source            # ScreenSource or DemoSource
        self.lock = threading.Lock()
        self.comps, self.comp_problems = compmod.load_all(gd)
        self.advisor = Advisor(gd, self.comps)
        self.read: dict = {}
        self.read_at = 0.0
        self.status = "starting"
        self.errors: list[str] = []
        self.last_shot = None
        self.manual = {"board": [], "hp": None, "locked_comp": None, "extra_items": [], "auto_track": True}
        if MANUAL_FILE.exists():
            try:
                self.manual.update(json.loads(MANUAL_FILE.read_text(encoding="utf-8")))
            except Exception:  # noqa: BLE001
                pass

    # --- background loop -----------------------------------------------------
    def loop(self):
        while True:
            t0 = time.time()
            try:
                shot, read, debug = self.source.tick()
                with self.lock:
                    self._track_purchases(self.read, read)
                    self.read = self._smooth(self.read, read)
                    self.read_at = time.time()
                    self.last_shot = (shot, debug)
                    seen = sum(v is not None for v in (read.get("gold"), read.get("stage"), read.get("level")))
                    self.status = "reading" if seen >= 2 else "waiting for game"
                    self.errors = (debug or {}).get("errors", [])[-3:]
            except Exception as e:  # noqa: BLE001
                with self.lock:
                    self.status = "error"
                    self.errors = [f"{e}"]
                traceback.print_exc()
            time.sleep(max(0.2, self.cfg["interval"] - (time.time() - t0)))

    @staticmethod
    def _smooth(old: dict, new: dict) -> dict:
        """Keep the last good number for a moment when one read fails
        (a unit walking over the gold, a menu open...)."""
        out = dict(new)
        for k in ("stage", "gold", "level", "xp"):
            if new.get(k) is None and old.get(k) is not None:
                misses = old.get("_miss_" + k, 0) + 1
                if misses <= 3:
                    out[k] = old[k]
                    out["_miss_" + k] = misses
        return out

    def _track_purchases(self, old: dict, new: dict):
        """A shop slot that empties while gold drops by its cost = you bought it."""
        if not self.manual.get("auto_track") or not old.get("shop") or not new.get("shop"):
            return
        if old.get("gold") is None or new.get("gold") is None:
            return
        bought = [o for o, n in zip(old["shop"], new["shop"]) if o and n is None]
        if not bought or any(o and n and o != n for o, n in zip(old["shop"], new["shop"])):
            return  # a reroll changes the other slots too
        cost = sum(self.data.champions[b].cost for b in bought if b in self.data.champions)
        if old["gold"] - new["gold"] == cost:
            self.manual["board"].extend(bought)
            self._save_manual()

    def _save_manual(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        MANUAL_FILE.write_text(json.dumps(self.manual), encoding="utf-8")

    # --- state ---------------------------------------------------------------
    def state(self) -> dict:
        with self.lock:
            r = dict(self.read)
            m = dict(self.manual)
        st = GameState(
            stage=r.get("stage"), gold=r.get("gold"), level=r.get("level"),
            xp=tuple(r["xp"]) if r.get("xp") else None, hp=m.get("hp"),
            shop=r.get("shop") or [], traits=r.get("traits") or {},
            bench_items=(r.get("bench_items") or []) + m.get("extra_items", []),
            board=m.get("board", []), locked_comp=m.get("locked_comp"),
        )
        out = self.advisor.advise(st)
        out["reader"] = {
            "status": self.status, "age": round(time.time() - self.read_at, 1) if self.read_at else None,
            "errors": self.errors, "engine": getattr(self.source, "engine_name", ""),
            "demo": getattr(self.source, "is_demo", False),
        }
        out["manual"] = {
            "board": [self.data.champions[u].name for u in m.get("board", []) if u in self.data.champions],
            "hp": m.get("hp"), "locked_comp": m.get("locked_comp"),
            "extra_items": [self.data.items[i].name for i in m.get("extra_items", []) if i in self.data.items],
            "auto_track": m.get("auto_track", True),
        }
        out["comp_problems"] = self.comp_problems
        return out


def make_app(c: Companion) -> Flask:
    app = Flask(__name__, static_folder=None)

    @app.get("/")
    def index():
        return send_from_directory(WEB, "index.html")

    @app.get("/api/state")
    def api_state():
        return jsonify(c.state())

    @app.get("/api/data")
    def api_data():
        d = c.data.to_json()
        d["comps"] = [x.name for x in c.comps]
        return jsonify(d)

    @app.post("/api/manual")
    def api_manual():
        body = request.get_json(force=True) or {}
        with c.lock:
            m = c.manual
            if "add_unit" in body and (ch := c.data.champ(body["add_unit"])):
                m["board"].append(ch.api)
            if "remove_unit" in body and (ch := c.data.champ(body["remove_unit"])) and ch.api in m["board"]:
                m["board"].remove(ch.api)
            if "add_item" in body and (it := c.data.item(body["add_item"])):
                m["extra_items"].append(it.api)
            if "remove_item" in body and (it := c.data.item(body["remove_item"])) and it.api in m["extra_items"]:
                m["extra_items"].remove(it.api)
            if "hp" in body:
                m["hp"] = int(body["hp"]) if body["hp"] not in (None, "") else None
            if "locked_comp" in body:
                m["locked_comp"] = body["locked_comp"] or None
            if "auto_track" in body:
                m["auto_track"] = bool(body["auto_track"])
            if body.get("new_game"):
                m.update(board=[], hp=100, locked_comp=None, extra_items=[])
                c.advisor._target = None
            c._save_manual()
        return jsonify(ok=True)

    @app.post("/api/reload")
    def api_reload():
        with c.lock:
            c.comps, c.comp_problems = compmod.load_all(c.data)
            c.advisor = Advisor(c.data, c.comps)
        return jsonify(ok=True, comps=len(c.comps), problems=c.comp_problems)

    @app.get("/api/debug.png")
    def api_debug():
        from .vision import annotate

        with c.lock:
            if not c.last_shot or c.last_shot[0] is None:
                return Response("no screenshot yet", status=404)
            shot, debug = c.last_shot
        img = annotate(shot, c.cfg, debug or {})
        ok, buf = cv2.imencode(".png", img)
        return Response(buf.tobytes(), mimetype="image/png")

    return app


class ScreenSource:
    """Screenshots the monitor the game is on and reads it."""

    is_demo = False

    def __init__(self, gd, cfg):
        import mss
        from .ocr import make_engine
        from .vision import Reader

        self._mss = mss.mss()
        self.monitor = self._mss.monitors[cfg["monitor"]]
        ocr = make_engine()
        self.engine_name = ocr.name
        self.reader = Reader(gd, cfg, ocr)

    def grab(self):
        import numpy as np

        return np.array(self._mss.grab(self.monitor))[:, :, :3].copy()

    def tick(self):
        shot = self.grab()
        read = self.reader.read(shot)
        return shot, read, self.reader.debug


class ImageSource(ScreenSource):
    """Reads a saved screenshot instead of the screen (for testing calibration)."""

    def __init__(self, gd, cfg, path):
        from .ocr import make_engine
        from .vision import Reader

        self.path = path
        ocr = make_engine()
        self.engine_name = ocr.name + " (image)"
        self.reader = Reader(gd, cfg, ocr)

    def grab(self):
        return cv2.imread(self.path, cv2.IMREAD_COLOR)


def main(argv=None):
    p = argparse.ArgumentParser(description="TFT second-screen companion")
    p.add_argument("--demo", action="store_true", help="fake game data, no screen reading")
    p.add_argument("--image", help="read this screenshot instead of the screen")
    p.add_argument("--data", help="use this Community Dragon JSON file instead of downloading")
    p.add_argument("--refresh", action="store_true", help="re-download game data now")
    p.add_argument("--port", type=int)
    a = p.parse_args(argv)

    cfg = cfgmod.load()
    if a.data:
        gd = datamod.parse(json.loads(Path(a.data).read_text(encoding="utf-8")), cfg.get("set_number"))
    else:
        print("Loading game data from Community Dragon…")
        gd = datamod.load(force=a.refresh, set_number=cfg.get("set_number"))
    print(f"{gd.set_name}: {len(gd.champions)} champions, {len(gd.traits)} traits, {len(gd.completed)} items")

    if a.demo:
        from .demo import DemoSource
        source = DemoSource(gd)
    elif a.image:
        source = ImageSource(gd, cfg, a.image)
    else:
        source = ScreenSource(gd, cfg)

    c = Companion(gd, cfg, source)
    threading.Thread(target=c.loop, daemon=True).start()
    port = a.port or cfg["port"]
    host = "0.0.0.0" if cfg.get("lan") else "127.0.0.1"
    print(f"\n  Open http://localhost:{port} on your second monitor.\n")
    make_app(c).run(host=host, port=port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()
