"""A small made-up set in Community Dragon's JSON shape, for tests and demos."""


def _trait(name, bps):
    return {"apiName": f"TFT99_{name}", "name": name, "desc": f"{name} things",
            "icon": f"ASSETS/UX/TraitIcons/Trait_Icon_99_{name}.TFT_Set99.tex",
            "effects": [{"minUnits": b, "maxUnits": 25, "style": 1, "variables": {}} for b in bps]}


def _champ(name, cost, traits, role):
    return {"apiName": f"TFT99_{name.replace(' ', '')}", "name": name, "cost": cost, "traits": traits,
            "role": role, "squareIcon": f"ASSETS/Characters/TFT99_{name}/HUD/TFT99_{name}_Square.TFT_Set99.tex"}


def _item(api, name, comp=()):
    return {"apiName": api, "name": name, "composition": list(comp), "desc": "", "effects": {},
            "icon": f"ASSETS/Maps/TFT/Icons/Items/Hexcore/{api}.TFT_Set13.tex", "tags": [], "unique": False}


BF, BOW, ROD, TEAR, VEST, CLOAK, BELT, GLOVES, SPAT, PAN = (
    "TFT_Item_BFSword", "TFT_Item_RecurveBow", "TFT_Item_NeedlesslyLargeRod", "TFT_Item_TearOfTheGoddess",
    "TFT_Item_ChainVest", "TFT_Item_NegatronCloak", "TFT_Item_GiantsBelt", "TFT_Item_SparringGloves",
    "TFT_Item_Spatula", "TFT_Item_FryingPan")


def build():
    traits = [_trait("Sorcerer", [2, 4, 6]), _trait("Bruiser", [2, 4, 6]), _trait("Sniper", [2, 4]),
              _trait("Guardian", [2, 4]), _trait("Duelist", [2, 4, 6]), _trait("Star Guardian", [3, 5, 7]),
              _trait("Chosen One", [1])]
    champs = [
        _champ("Ana", 1, ["Sorcerer", "Guardian"], "APCaster"),
        _champ("Bo", 1, ["Bruiser", "Duelist"], "ADFighter"),
        _champ("Cy", 1, ["Sniper", "Star Guardian"], "ADCarry"),
        _champ("Dee", 1, ["Guardian", "Bruiser"], "APTank"),
        _champ("Eli", 2, ["Sorcerer", "Star Guardian"], "APCaster"),
        _champ("Fay", 2, ["Duelist", "Sniper"], "ADCarry"),
        _champ("Gus", 2, ["Bruiser", "Guardian"], "ADTank"),
        _champ("Hal", 2, ["Star Guardian", "Duelist"], "ADFighter"),
        _champ("Ivy", 3, ["Sorcerer", "Duelist"], "APCaster"),
        _champ("Jax", 3, ["Bruiser", "Star Guardian"], "ADTank"),
        _champ("Kai", 3, ["Sniper", "Guardian"], "ADCarry"),
        _champ("Lux", 4, ["Sorcerer", "Star Guardian"], "APCarry"),
        _champ("Mo", 4, ["Bruiser", "Duelist"], "ADFighter"),
        _champ("Nia", 4, ["Sniper", "Duelist"], "ADCarry"),
        _champ("Oz", 5, ["Sorcerer", "Chosen One"], "APCaster"),
        _champ("Pip", 5, ["Guardian", "Star Guardian"], "APTank"),
        {"apiName": "TFT99_TrainingDummy", "name": "Target Dummy", "cost": 1, "traits": [], "role": ""},
    ]
    items = [_item(a, n) for a, n in [(BF, "B.F. Sword"), (BOW, "Recurve Bow"), (ROD, "Needlessly Large Rod"),
                                       (TEAR, "Tear of the Goddess"), (VEST, "Chain Vest"), (CLOAK, "Negatron Cloak"),
                                       (BELT, "Giant's Belt"), (GLOVES, "Sparring Gloves"), (SPAT, "Spatula"),
                                       (PAN, "Frying Pan")]]
    items += [
        _item("TFT_Item_InfinityEdge", "Infinity Edge", (BF, GLOVES)),
        _item("TFT_Item_LastWhisper", "Last Whisper", (BOW, GLOVES)),
        _item("TFT_Item_MadredsBloodrazor", "Giant Slayer", (BF, BOW)),
        _item("TFT_Item_GuinsoosRageblade", "Guinsoo's Rageblade", (BOW, ROD)),
        _item("TFT_Item_RabadonsDeathcap", "Rabadon's Deathcap", (ROD, ROD)),
        _item("TFT_Item_JeweledGauntlet", "Jeweled Gauntlet", (ROD, GLOVES)),
        _item("TFT_Item_BlueBuff", "Blue Buff", (TEAR, TEAR)),
        _item("TFT_Item_SpearOfShojin", "Spear of Shojin", (BF, TEAR)),
        _item("TFT_Item_ArchangelsStaff", "Archangel's Staff", (ROD, TEAR)),
        _item("TFT_Item_BrambleVest", "Bramble Vest", (VEST, VEST)),
        _item("TFT_Item_DragonsClaw", "Dragon's Claw", (CLOAK, CLOAK)),
        _item("TFT_Item_WarmogsArmor", "Warmog's Armor", (BELT, BELT)),
        _item("TFT_Item_GargoyleStoneplate", "Gargoyle Stoneplate", (VEST, CLOAK)),
        _item("TFT_Item_Deathblade", "Deathblade", (BF, BF)),
        _item("TFT99_Item_SorcererEmblemItem", "Sorcerer Emblem", (SPAT, ROD)),
        # Noise the parser must drop:
        _item("TFT5_Item_InfinityEdgeRadiant", "Radiant Infinity Edge", (BF, GLOVES)),
        _item("TFT4_Item_OldSorcererEmblem", "Old Emblem", (SPAT, ROD)),
        _item("TFT_Item_Broken", "@TFT_Item_Name@", (BF, BF)),
    ]
    sd = {"mutator": "TFTSet99", "name": "Testing Grounds", "number": 99, "champions": champs, "traits": traits}
    old = {"mutator": "TFTSet98", "name": "Old Set", "number": 98, "champions": champs[:3], "traits": traits[:2]}
    # A future set already in the file, roles not filled in yet: must be skipped.
    nxt = {"mutator": "TFTSet100", "name": "Next", "number": 100,
           "champions": [dict(c, role=None) for c in champs], "traits": traits}
    event = {"mutator": "TFTTurbo", "name": "Hyper Roll", "number": 100, "champions": champs[:2], "traits": traits[:1]}
    return {"items": items, "setData": [old, sd, nxt, event], "sets": {}}
