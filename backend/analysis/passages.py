"""独立前压区入口的原始通道、可判定高度和相邻通道。参照 RADAR.md。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Passage:
    areas: str
    low: int
    high: int
    adjacent: str = ""

    def check(self, area, z):
        if area and area in self.areas.split():
            return True if self.low <= z <= self.high else None
        if area and area in self.adjacent.split():
            return False
        return None


PASSAGES = {
    "de_mirage": {
        "TRamp": Passage("TRamp PalaceInterior", -280, -150, "BombsiteA"),
        "PalaceInterior": Passage("PalaceInterior", -100, 60, "BombsiteA"),
        "Middle": Passage("Middle TopofMid", -310, -140, "Catwalk"),
        "Apartments": Passage("Apartments", -100, 60, "BombsiteB"),
        "Underpass": Passage("Underpass", -420, -210, "Catwalk Ladder"),
    },
    "de_anubis": {
        "Canal": Passage("Canal", -210, -55, "Bridge"),
        "Bridge": Passage("Bridge", -45, 90, "Canal MidDoors"),
        "OutsideLong": Passage("OutsideLong", -25, 175),
        "Main": Passage("Main", -185, -60, "Canal"),
    },
    "de_dust2": {
        "Middle": Passage("Middle TopofMid", -150, 90, "LowerTunnel Catwalk"),
        "Catwalk": Passage("Catwalk ShortStairs", -10, 180, "Middle CTSpawn"),
        "UpperTunnel": Passage("UpperTunnel", 0, 135, "TunnelStairs LowerTunnel"),
        "LongDoors": Passage("LongDoors", -25, 120),
    },
    "de_inferno": {
        "Apartments": Passage("Apartments Balcony", 120, 350, "SecondMid Middle TopofMid"),
        "Banana": Passage("Banana", 60, 295, "Middle"),
        "Middle": Passage("Middle", 0, 200, "Banana Underpass"),
    },
    "de_cache": {
        "AMain": Passage("AMain", 1670, 1780, "BombsiteA Lockers"),
        "AHalls": Passage("AHalls Squeaky", 1660, 1780),
        "Mid": Passage("Mid", 1580, 1770, "MidRoof Garage Cubby"),
        "BMain": Passage("BMain", 1580, 1690),
    },
    "de_nuke": {
        "Outside": Passage("Outside", -495, -260, "Silo Roof"),
        "Lobby": Passage("Lobby", -495, -300, "Squeaky BombsiteA Hut Roof"),
        "Trophy": Passage("Trophy", -495, -300, "Control Vending"),
    },
}


def verdict(name, zone, area, z):
    # 已能辨认的上层通路不属于投影下方的前压区。
    if name == "de_mirage" and zone == "Underpass":
        if area in ("Catwalk", "Ladder") and z < -200:
            return None
        if area == "Underpass" and -200 <= z <= 30:
            return False
    if name == "de_cache" and zone == "Mid" and area == "Mid" and 1770 < z <= 1880:
        return False
    return PASSAGES[name][zone].check(area, z)
