import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixture import build  # noqa: E402
from tftc import data as datamod, comps as compmod, items as itemlogic  # noqa: E402
from tftc.advisor import Advisor, GameState  # noqa: E402
from tftc.ocr import Word  # noqa: E402
from tftc import vision  # noqa: E402


@pytest.fixture(scope="module")
def gd():
    return datamod.parse(build())


def api(gd, name):
    return gd.champ(name).api


# --- data --------------------------------------------------------------------

def test_picks_newest_standard_set(gd):
    assert gd.set_number == 99
    assert "Target Dummy" not in [c.name for c in gd.champions.values()]
    assert len(gd.champions) == 16


def test_set_override():
    assert datamod.parse(build(), set_number=100).set_number == 100
    assert datamod.parse(build(), set_number=98).set_number == 98


def test_items_parsed_and_noise_dropped(gd):
    names = {i.name for i in gd.items.values()}
    assert "Infinity Edge" in names and "Sorcerer Emblem" in names
    assert not any("Radiant" in n or "Old Emblem" in n or "@" in n for n in names)
    assert len(gd.components) == 10
    assert gd.recipe("TFT_Item_SparringGloves", "TFT_Item_BFSword").name == "Infinity Edge"


def test_asset_url():
    assert datamod.asset_url("ASSETS/Foo/Bar.TFT_Set13.tex") == datamod.ASSET_BASE + "assets/foo/bar.tft_set13.png"


def test_trait_breakpoints(gd):
    t = gd.traits["Sorcerer"]
    assert t.next_breakpoint(3) == 4 and t.active_breakpoint(3) == 2 and t.active_breakpoint(1) is None


# --- comps ---------------------------------------------------------------------

def test_auto_comps_reach_breakpoints(gd):
    comps = compmod.auto_comps(gd)
    assert comps
    for c in comps:
        assert len(c.units) == 8 and len(set(c.units)) == 8
        assert c.carry in c.units
        assert len(c.carry_items) == 3


def test_user_comps_parse_with_typos(gd):
    text = "# mine\nSorc Lux: Ana, Eli, Ivy, Lux, Oz, Gus | carry: Lux | items: Jeweled Gauntlet, Rabadons Deathcap, Blue Buff\nbad line\n"
    comps, problems = compmod.parse_user_comps(text, gd)
    assert len(comps) == 1
    c = comps[0]
    assert c.carry == api(gd, "Lux")
    assert [gd.items[i].name for i in c.carry_items] == ["Jeweled Gauntlet", "Rabadon's Deathcap", "Blue Buff"]
    assert problems and "line 3" in problems[0]


# --- items ---------------------------------------------------------------------

def test_best_items_by_profile(gd):
    ap = [i.name for i in itemlogic.best_items(gd, "ap")]
    tank = [i.name for i in itemlogic.best_items(gd, "tank")]
    ad = [i.name for i in itemlogic.best_items(gd, "ad")]
    assert "Rabadon's Deathcap" in ap or "Jeweled Gauntlet" in ap
    assert set(tank) <= {"Bramble Vest", "Dragon's Claw", "Warmog's Armor", "Gargoyle Stoneplate"}
    assert "Infinity Edge" in ad


def test_plan_builds_and_missing(gd):
    comps = ["TFT_Item_BFSword", "TFT_Item_SparringGloves", "TFT_Item_RecurveBow"]
    built, left = itemlogic.plan_builds(gd, comps, ["TFT_Item_InfinityEdge", "TFT_Item_LastWhisper"])
    assert [b.name for b in built] == ["Infinity Edge"] and left == ["TFT_Item_RecurveBow"]
    need = itemlogic.missing_components(gd, comps, ["TFT_Item_InfinityEdge", "TFT_Item_LastWhisper"])
    assert need == {"TFT_Item_SparringGloves": 1}


def test_emblem_valued_for_matching_comp(gd):
    emb = gd.item("Sorcerer Emblem")
    assert itemlogic.item_score(emb, "ap", gd, {"Sorcerer"}) > itemlogic.item_score(emb, "ap", gd, {"Bruiser"})


# --- advisor ---------------------------------------------------------------------

def _advisor(gd, extra=""):
    user, _ = compmod.parse_user_comps(
        "Sorc: Ana, Eli, Ivy, Lux, Oz, Gus, Dee, Pip | carry: Lux | items: Jeweled Gauntlet, Rabadon's Deathcap, Blue Buff\n"
        "Snipers: Cy, Fay, Kai, Nia, Gus, Dee, Mo, Bo | carry: Nia | items: Infinity Edge, Last Whisper, Giant Slayer\n" + extra, gd)
    return Advisor(gd, user)


def test_advisor_picks_comp_from_board(gd):
    adv = _advisor(gd)
    st = GameState(stage="3-2", gold=34, level=6, xp=(2, 36), board=[api(gd, n) for n in ("Ana", "Eli", "Ivy", "Gus")],
                   bench_items=["TFT_Item_NeedlesslyLargeRod", "TFT_Item_SparringGloves"],
                   shop=[api(gd, "Lux"), api(gd, "Bo"), None, api(gd, "Oz"), api(gd, "Cy")])
    out = adv.advise(st)
    assert out["target"]["name"] == "Sorc"
    assert out["items"]["build_now"][0]["item"] == "Jeweled Gauntlet"
    assert out["items"]["build_now"][0]["for"] == "Lux"
    buys = [s["name"] for s in out["shop"] if s and s["buy"]]
    assert "Lux" in buys and "Oz" in buys
    kinds = [t["kind"] for t in out["tips"]]
    assert "level" not in kinds  # level 6 at 3-2 is on time


def test_advisor_econ_tips(gd):
    adv = _advisor(gd)
    near = adv.advise(GameState(stage="2-3", gold=29, level=4))
    assert any(t["kind"] == "econ" and "+1 interest" in t["text"] for t in near["tips"])
    rich = adv.advise(GameState(stage="3-5", gold=64, level=6))
    assert any(t["kind"] in ("spend", "roll") for t in rich["tips"])
    low = adv.advise(GameState(stage="4-1", gold=30, level=7, hp=25))
    assert low["tips"][0]["kind"] == "roll"


def test_advisor_levels_when_behind(gd):
    adv = _advisor(gd)
    out = adv.advise(GameState(stage="4-2", gold=60, level=6, xp=(10, 36)))
    lvl = [t for t in out["tips"] if t["kind"] == "level"]
    assert lvl and "Level to 7" in lvl[0]["text"]


def test_advisor_pivot(gd):
    adv = _advisor(gd)
    sorc = [api(gd, n) for n in ("Ana", "Eli", "Ivy")]
    adv.advise(GameState(stage="3-1", gold=20, level=6, board=sorc))
    snipers = [api(gd, n) for n in ("Cy", "Fay", "Kai", "Nia", "Mo", "Bo")]
    out = adv.advise(GameState(stage="3-5", gold=20, level=7, board=snipers,
                               bench_items=["TFT_Item_BFSword", "TFT_Item_SparringGloves"]))
    assert out["pivot"] and out["pivot"]["to"] == "Snipers"
    assert out["tips"][0]["kind"] == "pivot"


def test_advisor_with_nothing_read(gd):
    out = _advisor(gd).advise(GameState())
    assert out["status"]["gold"] is None and isinstance(out["tips"], list)


# --- screen-reading parsers --------------------------------------------------------

@pytest.mark.parametrize("text,want", [("3-2", "3-2"), ("Stage 4 - 1", "4-1"), ("5—3", "5-3"), ("l-2", "1-2"), ("", None), ("12", None)])
def test_parse_stage(text, want):
    assert vision.parse_stage(text) == want


def test_parse_numbers():
    assert vision.parse_int("52") == 52
    assert vision.parse_int("5O") == 50
    assert vision.parse_int("gold") is None
    assert vision.parse_int("Gold: 4l") == 41
    assert vision.parse_level("Lvl. 7") == 7
    assert vision.parse_level("Lv 10") == 10
    assert vision.parse_xp("12/36") == (12, 36)
    assert vision.parse_xp("36/12") is None


def test_parse_traits_geometry(gd):
    words = [Word("3", 40, 10, 8, 14), Word("Sorcerer", 60, 10, 60, 14), Word("2", 60, 26, 6, 10), Word(">", 70, 26, 6, 10),
             Word("4", 80, 26, 6, 10), Word("2", 40, 50, 8, 14), Word("Brulser", 60, 50, 55, 14),
             Word("1", 40, 90, 8, 14), Word("Star", 60, 90, 30, 14), Word("Guardian", 95, 90, 60, 14)]
    t = vision.parse_traits(words, list(gd.traits))
    assert t["Sorcerer"] == 3 and t["Bruiser"] == 2 and t["Star Guardian"] == 1


def test_shop_name_matching(gd):
    names = [c.name for c in gd.champions.values()]
    assert vision.match_shop_name("Lux 4", names) == "Lux"
    assert vision.match_shop_name("Ivv", names) is None or vision.match_shop_name("Ivv", names) == "Ivy"
    assert vision.match_shop_name("", names) is None


def test_item_matcher_finds_icons(gd, tmp_path, monkeypatch):
    rng = np.random.default_rng(1)
    monkeypatch.setattr(vision, "ICON_DIR", tmp_path)
    # Make fake icons with distinct patterns, then paste two into a "screen".
    icons = {}
    for it in gd.components:
        img = (rng.random((48, 48, 3)) * 255).astype(np.uint8)
        import cv2
        cv2.imwrite(str(tmp_path / f"{it.api}.png"), img)
        icons[it.api] = img
    import cv2
    monkeypatch.setattr(vision.ItemMatcher, "_icon", staticmethod(
        lambda a, url: cv2.imread(str(tmp_path / f"{a}.png")) if (tmp_path / f"{a}.png").exists() else None))
    m = vision.ItemMatcher(gd)
    screen = np.full((300, 200, 3), 30, np.uint8)
    screen[20:68, 30:78] = icons["TFT_Item_BFSword"]
    screen[150:198, 100:148] = icons["TFT_Item_ChainVest"]
    found = sorted(h[0] for h in m.find(screen, 48, 0.8))
    assert found == ["TFT_Item_BFSword", "TFT_Item_ChainVest"]


def test_purchase_tracking(gd):
    from tftc.server import Companion

    class Src:
        pass

    c = Companion(gd, {"interval": 1}, Src())
    c.manual = {"board": [], "auto_track": True, "extra_items": []}
    c._save_manual = lambda: None
    lux, bo, cy = api(gd, "Lux"), api(gd, "Bo"), api(gd, "Cy")
    c._track_purchases({"shop": [lux, bo, cy, None, None], "gold": 30}, {"shop": [lux, None, cy, None, None], "gold": 29})
    assert c.manual["board"] == [bo]
    # A reroll (other slots change) is not a purchase.
    c._track_purchases({"shop": [lux, bo, cy, None, None], "gold": 30}, {"shop": [cy, None, lux, None, None], "gold": 28})
    assert c.manual["board"] == [bo]
