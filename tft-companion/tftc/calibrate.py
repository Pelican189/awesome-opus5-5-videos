"""Mark where things are on your screen, once.

    python -m tftc.calibrate             takes a screenshot after a 5 s countdown
                                         (switch to TFT, mid-game, shop open)
    python -m tftc.calibrate shot.png    uses a screenshot you saved

For each box: drag a rectangle, press ENTER (or SPACE) to accept,
press C to keep the current box, ESC to stop.
"""
from __future__ import annotations

import sys
import time

import cv2
import numpy as np

from . import config as cfgmod
from .data import CACHE_DIR


def _grab(monitor: int) -> np.ndarray:
    import mss

    for s in range(5, 0, -1):
        print(f"  Screenshot in {s}… switch to TFT now")
        time.sleep(1)
    with mss.mss() as sct:
        return np.array(sct.grab(sct.monitors[monitor]))[:, :, :3].copy()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cfg = cfgmod.load()
    if argv:
        shot = cv2.imread(argv[0], cv2.IMREAD_COLOR)
        if shot is None:
            sys.exit(f"Can't read {argv[0]}")
    else:
        shot = _grab(cfg["monitor"])
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(CACHE_DIR / "calibration.png"), shot)

    H, W = shot.shape[:2]
    view_scale = min(1.0, 1500 / W, 850 / H)  # fit the picker window on screen
    view = cv2.resize(shot, None, fx=view_scale, fy=view_scale) if view_scale < 1 else shot.copy()
    win = "TFT companion calibration"

    def pick(prompt: str, current=None):
        img = view.copy()
        if current:
            x, y, w, h = current
            cv2.rectangle(img, (int(x * W * view_scale), int(y * H * view_scale)),
                          (int((x + w) * W * view_scale), int((y + h) * H * view_scale)), (0, 200, 255), 1)
        cv2.putText(img, prompt, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4)
        cv2.putText(img, prompt, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        r = cv2.selectROI(win, img, showCrosshair=False, fromCenter=False)
        if r[2] < 3 or r[3] < 3:
            return None
        x, y, w, h = (v / view_scale for v in r)
        return [round(x / W, 4), round(y / H, 4), round(w / W, 4), round(h / H, 4)]

    print(__doc__)
    for name, help_text in cfgmod.REGION_HELP.items():
        print(f"  Box: {help_text}")
        r = pick(f"Select {help_text}  (ENTER=ok, C=keep old)", cfg["regions"].get(name))
        if r:
            cfg["regions"][name] = r
    print("  Box: ONE item icon on your item bench (sets the icon size); skip with C if you have no items")
    r = pick("Select ONE item icon on the item bench (or C to skip)")
    if r:
        cfg["item_icon_px"] = round(max(r[2], r[3] * H / W), 4)
    cv2.destroyAllWindows()
    cfgmod.save(cfg)
    print(f"\n  Saved to {cfgmod.CONFIG_FILE}. Start the app and check /api/debug.png.")


if __name__ == "__main__":
    main()
