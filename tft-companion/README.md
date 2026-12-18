# TFT Companion

A second-screen helper for Teamfight Tactics. It reads your game from the
screen and shows, on another monitor (or your phone):

- **Do now:** level, roll, hold for interest, slam an item, what to buy
- **Your comp:** the comp that best fits your units, traits and items, plus
  close alternatives, and a **pivot alert** when another comp clearly fits better
- **Items:** what to build now and for which unit, which components to hold,
  what to grab on carousel
- **Shop:** BUY / MAYBE / SKIP for each of the 5 shop slots, with the reason

It never touches the game: it only takes screenshots, like a screen recorder.
It doesn't read game memory, send inputs or draw over the game.

> **About Riot's rules:** Riot allows companion apps, but bans tools that make
> decisions for you inside the game, for example augment win-rate overlays
> shown during augment selection. This app stays on a separate screen and gives
> general advice, not augment stats, but whether it's allowed is Riot's call.
> Use it at your own risk; it's safest for practice and normal games.

## What it reads, and what it can't

| Thing | How | Notes |
|---|---|---|
| Stage, gold, level, XP | text recognition | reliable once calibrated |
| Shop (5 champions) | reads the names on the cards | reliable |
| Active traits | reads the trait tracker on the left | good |
| Items on your item bench | matches the game's own item icons | decent; add misses by hand |
| Your units | **bought units are added automatically** when a shop slot empties and your gold drops by its cost | the 3D units on the board can't be read reliably, so you fix this list by hand when you sell |
| HP | you type it | your HP's position on screen changes as the standings change |

## Setup (Windows 10/11)

1. Install **Python 3.11 or newer** from <https://www.python.org/downloads/> and
   tick **"Add python.exe to PATH"** during install.
2. Download this folder and double-click **`setup.bat`**. It installs
   everything into a local `.venv` folder.
3. Set TFT to **Borderless** or **Fullscreen** on your main monitor.
4. **Calibrate once.** Start a TFT game (a practice game is fine), wait until
   you have a shop, traits and an item. Then double-click **`calibrate.bat`**,
   switch to TFT within 5 seconds, and draw a box around each thing it asks for
   (ENTER to accept a box, C to keep the old one).
5. Double-click **`start.bat`**. It opens <http://localhost:5757>; drag that
   browser window onto your second monitor.

Try it without the game first: **`demo.bat`** plays a fake game in the page.

The first start downloads the current set's data from Community Dragon
(raw.communitydragon.org) and caches it in `cache/`. It refreshes every 12
hours, so new patches are picked up automatically.

### Checking that it reads correctly

Click **Debug view** in the page. It shows your screen with yellow boxes where
the app reads, and what it read in each box. If a box is off, run
`calibrate.bat` again. If gold or stage stay empty, the box is probably too
tight around the number; draw it a bit bigger.

If you use more than one monitor and TFT isn't on your main one, set
`"monitor": 2` in `config.json` (created by calibration).

### Using your phone instead of a second monitor

Set `"lan": true` in `config.json`, restart, and open
`http://<your PC's IP>:5757` on your phone (same Wi-Fi). Windows Firewall
will ask to allow Python the first time.

## Comps: built-in and your own

Out of the box the app builds comps from the current set's traits: for each
strong trait it puts together a level-8 board, picks the carry and suggests
items for it. These boards make sense but **aren't meta-tested**.

For better advice, put the comps you actually play into **`comps.txt`** (setup
creates it from `comps.example.txt`), one per line:

```
Comp name: Unit, Unit, Unit, Unit, Unit, Unit, Unit, Unit | carry: Unit | items: Item, Item, Item
```

Copy them from MetaTFT, tactics.tools or Mobalytics each patch. Small typos
are fixed automatically, and mistakes are listed in the page. Your comps get a
green "yours" tag and win ties against the built-in ones.

You can also lock a comp from the dropdown in the page. Then it stops
auto-picking and won't show pivot alerts.

## How the advice works

- **Leveling:** the standard "fast 8" timings (level 4 at 2-1, 5 at 2-5, 6 at
  3-2, 7 at 4-1, 8 at 4-2, 9 at 5-2). For reroll comps (1- to 3-cost carry) it
  holds you at the right level and tells you to slow roll above 50 gold.
- **Economy:** interest is 1 gold per 10 banked, capped at 5. It tells you to
  hold when you're 1 to 3 gold short of the next 10, and to spend when you're
  over 50.
- **Rolling:** roll down at stage 4 for 4-cost carries, slow roll for reroll
  comps, roll to stabilize when HP is 40 or less.
- **Items:** builds your comp's best-in-slot items when you have the parts.
  In stages 1 to 3 it suggests slamming a strong item rather than sitting on
  components. It also tells you which component to take on carousel.
- **Pivots:** comps are scored out of 100 on units you own, traits you have,
  how well your components fit their items, and what's in your shop. When
  another comp scores 8+ points higher than the one you're on, before stage 4-2,
  you get a pivot alert listing which units carry over.
- **Shop odds** at your level are shown in the top bar. They're the usual
  values; Riot adjusts them in some sets.

## Files

```
tftc/data.py       loads champions, traits, items from Community Dragon
tftc/vision.py     reads the screenshot (text recognition + item icons)
tftc/ocr.py        Windows' built-in text recognition (Tesseract as a fallback)
tftc/comps.py      built-in comps + your comps.txt
tftc/items.py      which items suit which unit, what to build
tftc/advisor.py    turns everything into advice
tftc/server.py     background reader + the web page's API
tftc/web/          the page
tftc/calibrate.py  the box-drawing tool
tests/             tests, with a made-up set
```

Run the tests with `pip install pytest` and then `python -m pytest tests`.
