"""0.4.0 雷达坐标与独立的站位、前压、入口标定。参照见 RADAR.md。"""

from dataclasses import dataclass
from math import isfinite

Point = tuple[int, int]
Rect = tuple[int, int, int, int]
Line = list[Point]
UP = "upper"
LOW = "lower"


def inside(rect: Rect, u: float, v: float) -> bool:
    left, top, right, bottom = rect
    return left <= u < right and top <= v < bottom


@dataclass(frozen=True)
class Gate:
    """入口要求地点和坐标同时命中。线段从入口沿通路进入包点。"""
    name: str
    site: str
    areas: str
    rect: Rect
    line: Line
    upper_line: Line | None = None


@dataclass(frozen=True)
class Radar:
    origin: Point
    scale: float
    spawns: tuple[Point, Point]  # CT、T
    sites: tuple[Point, Point]  # A、B
    # 按顺序划分，已分配的区域不再进入后面的区域。
    partitions: list[tuple[str, Rect]]
    pushes: dict[str, Rect]
    gates: list[Gate]
    split: int | None = None

    def project(self, x, y, z):
        if not all(v is not None and isfinite(v) for v in (x, y, z)):
            return None
        u, v = (x - self.origin[0]) / self.scale, (self.origin[1] - y) / self.scale
        if not inside((0, 0, 1024, 1024), u, v) or not -10000 <= z <= 10000:
            return None
        return u, v, LOW if self.split is not None and z < self.split else UP

    def zone_at(self, u, v, floor):
        if floor == LOW:
            return "BombsiteB"
        return next((zone for zone, rect in self.partitions if inside(rect, u, v)), None)

    def push_at(self, u, v, floor):
        if floor == UP:
            return next((key for key, rect in self.pushes.items() if inside(rect, u, v)), None)
        return None

    def entrance(self, site, area, u, v, floor):
        found = [g.name for g in self.gates if g.site == site and area in g.areas.split()
                 and floor == self.floor(site) and inside(g.rect, u, v)]
        return found[0] if len(found) == 1 else None

    def floor(self, site):
        return LOW if site == "B" and self.split is not None else UP

    def public(self, name):
        from analysis.route_lines import add_lines

        floors = [{"id": UP, "image": f"/radar/{name}.png"}]
        if self.split is not None:
            floors.append({"id": LOW, "image": f"/radar/{name}_lower.png"})
        routes = []
        for gate in self.gates:
            segments = [{"floor": self.floor(gate.site), "line": gate.line}]
            if gate.upper_line:
                segments.insert(0, {"floor": UP, "line": gate.upper_line})
            routes.append({"id": gate.name, "site": gate.site, "segments": segments})
        branches = add_lines(name, routes)
        for route in routes:
            route["id"] = "via:" + route["id"]
        for branch in branches:
            branch["group"] = "via:" + branch["group"]
            branch["steps"] = ["via:" + key for key in branch["steps"]]
        return {
            "floors": floors,
            "zones": (["BombsiteA", "Ramp", "Outside", "BombsiteB"] if self.split is not None
                      else ["BombsiteA", "Middle", "BombsiteB"]),
            "spawns": [{"side": side, "floor": UP, "point": pt} for side, pt in zip(("CT", "T"), self.spawns)],
            "sites": [{"site": s, "floor": self.floor(s), "point": pt} for s, pt in zip("AB", self.sites)],
            "pushes": [{"id": key, "floor": UP, "polygon": [(l, t), (r, t), (r, b), (l, b)]}
                       for key, (l, t, r, b) in self.pushes.items()],
            "routes": routes, "branches": branches,
        }


A, M, B = "BombsiteA", "Middle", "BombsiteB"
ALL = (0, 0, 1024, 1024)

MAPS = {
    "de_mirage": Radar(
        (-3230, 1713), 5, ((302, 722), (889, 375)), ((554, 777), (233, 288)),
        [(B, (0, 0, 384, 580)), (B, (384, 0, 640, 240)), (A, (0, 605, 1024, 1024)), (M, ALL)],
        {"TRamp": (680, 595, 810, 696), "PalaceInterior": (679, 709, 860, 830),
         "Middle": (474, 442, 732, 508), "Apartments": (284, 157, 437, 237),
         "Underpass": (438, 267, 493, 410)},
        [Gate("TRamp", "A", "TRamp PalaceInterior", (645, 594, 755, 696), [(736, 654), (685, 654), (640, 661), (601, 694)]),
         Gate("PalaceInterior", "A", "PalaceInterior Scaffolding", (624, 696, 760, 850), [(738, 807), (655, 807), (655, 743), (601, 743)]),
         Gate("Connector", "A", "Connector Stairs", (474, 504, 579, 675), [(506, 498), (506, 603), (536, 652), (536, 711)]),
         Gate("Jungle", "A", "Jungle", (400, 576, 511, 670), [(420, 613), (476, 613), (502, 656), (512, 697)]),
         Gate("Apartments", "B", "Apartments Truck", (151, 140, 442, 243), [(400, 198), (310, 198), (245, 198), (239, 255)]),
         Gate("Catwalk", "B", "Catwalk", (383, 230, 520, 436), [(465, 415), (473, 347), (473, 291), (357, 291)]),
         Gate("Shop", "B", "Shop", (155, 388, 335, 503), [(308, 457), (256, 457), (256, 413), (256, 365)])]),
    "de_dust2": Radar(
        (-2476, 3239), 4.4, ((621, 183), (383, 919)), ((815, 165), (210, 125)),
        [(B, (0, 0, 352, 1024)), (A, (610, 0, 1024, 1024)), (M, ALL)],
        {"LongDoors": (678, 483, 819, 670), "Catwalk": (512, 380, 622, 556),
         "Middle": (429, 412, 512, 659), "UpperTunnel": (66, 364, 308, 510)},
        [Gate("LongA", "A", "LongA ARamp", (831, 92, 952, 552), [(895, 457), (895, 276), (886, 161), (836, 161)]),
         Gate("ExtendedA", "A", "ExtendedA ShortStairs", (591, 92, 753, 410), [(563, 407), (648, 407), (652, 174), (785, 174)]),
         Gate("UpperTunnel", "B", "UpperTunnel", (43, 308, 302, 522), [(171, 451), (105, 451), (105, 317), (151, 273)]),
         Gate("BDoors", "B", "BDoors", (244, 141, 410, 300), [(418, 234), (323, 234), (277, 239), (225, 239)]),
         Gate("Hole", "B", "Hole", (237, 72, 300, 150), [(305, 195), (301, 128), (225, 128)])]),
    "de_cache": Radar(
        (-2000, 3250), 5.5, ((93, 446), (917, 595)), ((331, 269), (351, 810)),
        [(A, (0, 0, 1024, 422)), (B, (0, 626, 1024, 1024)), (M, ALL)],
        {"AMain": (455, 234, 603, 360), "AHalls": (418, 172, 544, 229),
         "Mid": (427, 486, 560, 618), "BMain": (422, 673, 560, 802)},
        [Gate("AMain", "A", "AMain ForkLift ABoost", (351, 229, 548, 358), [(492, 353), (490, 281), (410, 281), (361, 281)]),
         Gate("Squeaky", "A", "Squeaky AHalls", (370, 165, 543, 256), [(489, 196), (411, 196), (411, 243), (362, 258)]),
         Gate("Highway", "A", "Highway Ladder Toxic ElectricalBox Catwalk", (250, 329, 360, 515), [(335, 494), (335, 392), (335, 321)]),
         Gate("BMain", "B", "BMain BHalls", (405, 669, 632, 817), [(547, 747), (456, 747), (430, 706), (382, 706)]),
         Gate("Checkers", "B", "Checkers", (298, 623, 438, 686), [(422, 649), (347, 649), (347, 727)]),
         Gate("TreeRoom", "B", "TreeRoom", (150, 658, 260, 790), [(207, 688), (207, 754), (289, 754)])]),
    "de_inferno": Radar(
        (-2087, 3870), 4.9, ((917, 376), (88, 704)), ((829, 699), (498, 227)),
        [(B, (0, 0, 1024, 470)), (B, (365, 470, 511, 605)), (A, (682, 465, 1024, 1024)),
         (A, (524, 732, 682, 1024)), (M, ALL)],
        {"Banana": (406, 399, 519, 580), "Middle": (423, 596, 608, 702),
         "Apartments": (572, 702, 706, 864)},
        [Gate("Banana", "B", "Banana", (398, 299, 640, 619), [(466, 447), (523, 364), (585, 360), (585, 253), (543, 233)]),
         Gate("Ruins", "B", "Ruins CTSpawn", (579, 75, 756, 323), [(700, 232), (618, 232), (547, 232)]),
         Gate("TopofMid", "A", "TopofMid Quad", (663, 636, 765, 829), [(638, 678), (714, 678), (714, 779), (823, 779), (823, 734)]),
         Gate("Arch", "A", "Arch Library TopofMid", (699, 459, 962, 630), [(740, 558), (903, 558), (903, 697), (862, 697)]),
         Gate("Apartments", "A", "Apartments Balcony Pit", (604, 710, 984, 865), [(847, 854), (847, 817), (847, 762)])]),
    "de_anubis": Radar(
        (-2796, 3328), 5.22, ((444, 218), (485, 938)), ((762, 274), (328, 506)),
        [(B, (0, 0, 447, 1024)), (A, (646, 0, 1024, 1024)), (M, ALL)],
        {"Main": (781, 392, 887, 499), "Bridge": (478, 550, 601, 699),
         "Canal": (444, 558, 478, 635), "OutsideLong": (176, 592, 292, 699)},
        [Gate("Main", "A", "Main Fountain", (768, 224, 893, 488), [(842, 451), (846, 366), (844, 327), (807, 321), (789, 281)]),
         Gate("Walkway", "A", "Walkway", (606, 291, 760, 402), [(636, 377), (699, 377), (752, 322), (767, 290)]),
         Gate("Heaven", "A", "Heaven", (652, 180, 766, 325), [(737, 208), (737, 241), (758, 267)]),
         Gate("OutsideLong", "B", "OutsideLong", (126, 518, 300, 692), [(272, 662), (212, 617), (210, 581), (268, 528)]),
         Gate("Connector", "B", "Connector", (355, 551, 452, 632), [(423, 603), (414, 569), (354, 569), (354, 529)]),
         Gate("Bricks", "B", "Bricks Alley BackofB", (267, 376, 440, 546), [(304, 394), (304, 439), (353, 485), (353, 505)])]),
    "de_nuke": Radar(
        (-3453, 2887), 7, ((858, 473), (226, 566)), ((588, 512), (582, 573)),
        [("Ramp", (0, 0, 1024, 450)), ("Outside", (0, 625, 1024, 1024)),
         ("Outside", (693, 450, 1024, 625)), (A, ALL)],
        {"Lobby": (416, 508, 529, 611), "Trophy": (449, 448, 519, 508),
         "Outside": (386, 633, 549, 759)},
        [Gate("Squeaky", "A", "Squeaky Vents", (461, 577, 587, 635), [(477, 593), (544, 593), (577, 566)]),
         Gate("Hut", "A", "Hut HutRoof", (518, 505, 582, 601), [(480, 547), (548, 547), (578, 524)]),
         Gate("Mini", "A", "Mini", (555, 608, 632, 686), [(592, 660), (592, 612), (592, 564)]),
         Gate("Rafters", "A", "Rafters Heaven", (536, 438, 687, 543), [(668, 468), (620, 468), (611, 517)]),
         Gate("Ramp", "B", "Ramp", (505, 295, 655, 445), [(613, 370), (613, 446), (583, 468), (583, 508)], [(548, 406), (603, 406), (613, 370)]),
         Gate("Decon", "B", "Decon", (478, 551, 590, 655), [(518, 620), (518, 598), (567, 598)]),
         Gate("Observation", "B", "Observation", (615, 445, 709, 641), [(660, 604), (660, 553), (606, 553)])],
        split=-495),
}
