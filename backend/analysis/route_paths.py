"""首次进点触发者的个人来路。原始通道按时间排列，投影和高度用于校验方向。"""

from collections import Counter
from dataclasses import dataclass
from itertools import groupby, pairwise

from analysis.radar import LOW, UP, inside


@dataclass(frozen=True, slots=True)
class Sample:
    area: str
    u: float
    v: float
    floor: str
    z: float

    def within(self, bounds):
        return inside(bounds, self.u, self.v)


def _nuke(gate, runs):
    if gate not in ("Decon", "Observation"):
        return []
    # 地下通道允许折返楼梯。最后一次离开外场后换走管道、斜坡等即不再接续。
    origin = next((i for i in reversed(range(len(runs))) if runs[i][0].area == "Outside"), None)
    if origin is None:
        return []
    outside = runs[origin][-1]
    first = runs[origin + 1][0]
    if not (outside.floor == first.floor == UP and first.area == "Secret"
            and outside.u < first.u and outside.within((646, 734, 686, 778))
            and first.within((660, 734, 694, 778))):
        return []
    descended = connected = False
    for run in runs[origin + 1:]:
        area = run[0].area
        if area == "Secret":
            if any(not p.within((660, 686, 734, 780)) for p in run):
                return []
            for a, b in pairwise(run):
                if a.floor == b.floor:
                    continue
                # 只有楼梯西至东的连续下行能建立跨层证据。上行或异常跳点撤销前次下行。
                descended = (a.floor == UP and b.floor == LOW and a.z > b.z and 0 < b.u - a.u < 10
                             and a.within((677, 743, 716, 777)) and b.within((677, 743, 716, 777)))
                connected = False
        elif any(p.floor != LOW for p in run):
            return []
        elif area == "Tunnels":
            if descended and run[0].within((686, 664, 737, 712)) and run[0].z < -560:
                connected = True
        elif area not in ("Decon", "Observation") or not connected:
            return []
    return ["Outside", "Secret"] if connected else []


def _water(runs):
    """以最后一次连续水路为准。只到过上层大区不能证明下水。"""
    water = runs[-1]
    if len(runs) < 2 or min(p.z for p in water) > -90:
        return []
    prior = runs[-2]
    a, b = prior[-1], water[0]
    if (a.area == "TSideUpper" and a.z > b.z and a.within((735, 485, 802, 568))
            and b.within((735, 485, 797, 568)) and a.z > -36):
        return ["TSideUpper"]
    # 踏入水区的第一帧可能还在起跳，核对该段的落水高度。
    if (a.area == "TStairs" and b.within((650, 612, 713, 653)) and a.v > b.v
            and a.z > min(p.z for p in water)):
        return ["TStairs"]
    if (a.area == "MidDoors" and len(runs) >= 3 and runs[-3][0].area == "Bridge"
            and b.within((539, 545, 614, 608)) and prior[0].v < a.v and a.z > b.z):
        return ["Bridge", "MidDoors"]
    return []


def _anubis(gate, runs):
    names = [run[0].area for run in runs]
    if gate in ("Connector", "Main"):
        if names[-1] == "Fountain":
            runs, names = runs[:-1], names[:-1]
        if names[-2:] == ["Canal", gate]:
            return [*_water(runs[:-1]), "Canal"]
    if gate == "Walkway" and names[-2:] == ["Middle", gate]:
        if names[-3:-2] == ["Bridge"] or names[-4:-2] == ["Bridge", "MidDoors"]:
            return ["Bridge", "Middle"]
    if gate == "Heaven" and names[-2:] == ["Walkway", gate]:
        return ["Walkway"]
    if gate == "Bricks" and names[-3:] == ["Middle", "PalaceInterior", gate]:
        return ["Middle", "PalaceInterior"]
    return []


def _dust2(gate, runs):
    names = [run[0].area for run in runs]
    if gate == "UpperTunnel":
        if names[-4:] == ["Middle", "LowerTunnel", "TunnelStairs", gate]:
            a, b = runs[-2][0], runs[-2][-1]
            if a.z < -30 and b.z > 0 and a.u > b.u and a.v < b.v:
                return names[-4:-1]
        # 从上洞试探楼梯又原路折返，不算由下洞上楼。
        if names[-4:] == ["OutsideTunnel", gate, "TunnelStairs", gate] and min(p.z for p in runs[-2]) >= 0:
            return ["OutsideTunnel"]
        if names[-2:] == ["OutsideTunnel", gate] and runs[-1][0].v < runs[-2][-1].v:
            return ["OutsideTunnel"]
    if gate == "ExtendedA":
        if names[-1] == gate:
            names, runs = names[:-1], runs[:-1]
        if names[-2:] == ["Catwalk", "ShortStairs"] and len(names) >= 3:
            if names[-6:-2] == ["UpperTunnel", "TunnelStairs", "LowerTunnel", "Middle"]:
                a, b = runs[-5][0], runs[-5][-1]
                if a.z > 0 and b.z < -30 and a.u < b.u and a.v > b.v:
                    return ["UpperTunnel", "LowerTunnel", "Middle"]
            if names[-3] in ("Middle", "TopofMid"):
                return [names[-3]]
    if gate in ("BDoors", "Hole") and (names[-2:] == ["MidDoors", gate]
                                       or names[-3:] == ["MidDoors", "BDoors", "Hole"]):
        return ["MidDoors"]
    return []


def _cache(gate, runs):
    names = [run[0].area for run in runs]
    if gate == "Checkers" and names[-3:] == ["Mid", "Vents", gate]:
        a, b = runs[-2][0], runs[-2][-1]
        if a.u > b.u and all(p.within((408, 601, 487, 669)) and 1700 <= p.z <= 1800 for p in runs[-2]):
            return ["Mid", "Vents"]
    if gate == "Highway":
        while names and names[-1] in ("Ladder", "Toxic", "ElectricalBox", "Truck", "Catwalk"):
            names.pop()
        if names[-2:] == ["Mid", gate] and runs[len(names) - 1][0].v > runs[-1][-1].v:
            return ["Mid"]
    if gate == "BMain" and names[-1] == gate:
        # 阳光房以及同一厅门内的来回不改变最后进入 B 厅的来源。
        i = len(runs) - 1
        while i and names[i - 1] in ("BMain", "BHalls", "SunRoom"):
            i -= 1
        if names[i] == "BHalls":
            hall = runs[i][0]
            if i and names[i - 1] == "OutsideB" and hall.within((599, 685, 661, 760)):
                return ["OutsideB", "BHalls"]
            if names[max(0, i - 2):i] == ["Garage", "Useless"] and hall.within((510, 649, 584, 693)):
                return ["Garage", "BHalls"]
            return ["BHalls"]
    return []


def _inferno(gate, runs):
    names = [run[0].area for run in runs]
    if gate == "Apartments" and names[-2:] == ["Apartments", "Balcony"] and runs[-1][0].z > 210:
        return ["BalconyApproach"]
    if gate != "TopofMid":
        return []
    if names[-1] == "Quad":
        names, runs = names[:-1], runs[:-1]
    if names[-2:] == ["Apartments", gate]:
        apt = runs[-2]
        if (any(p.within((650, 765, 710, 875)) and p.z > 225 for p in apt)
                and apt[-1].within((650, 695, 716, 755)) and apt[-1].z < 180):
            return ["BalconyApproach", "Boiler"]
        if names[-4:-2] == ["Middle", gate] and max(p.z for p in apt) < 180:
            return ["Middle"]
    if names[-2:] == ["Middle", gate]:
        return ["Middle"]
    return []


_UPSTREAM = {
    "de_nuke": _nuke, "de_anubis": _anubis, "de_cache": _cache,
    "de_dust2": _dust2, "de_inferno": _inferno,
}


def trace(name, gate, history):
    """history 只含本人的连续存活片段，正序截止至本次最后入口。"""
    if find := _UPSTREAM.get(name):
        runs = [list(run) for _, run in groupby(history, key=lambda p: p.area)]
        return [*find(gate, runs), gate]
    return [gate]


def majority(approaches, total):
    """分母含未确认入口者。完整来路没有多数时只核对最后入口。"""
    for choices in ((tuple(a["steps"]) for a in approaches), ((a["route"],) for a in approaches)):
        for steps, count in Counter(choices).items():
            if count * 2 > total:
                group = "Secret" if "Secret" in steps else steps[-1]
                return steps[-1], {"group": "via:" + group, "steps": ["via:" + k for k in steps]}
    return None, None


def route_labels(name, places, radar):
    """展示用路线词独立于原始地点。Inferno 的同名入口对应不同点位。"""
    if not radar:
        return places
    by_key = dict(places)
    if name == "de_inferno":
        by_key.update(TopofMid=places["inferno-1746607062829"], Boiler=places["inferno-1746607249909"],
                      Apartments=places["inferno-1746607005160"], BalconyApproach=places["inferno-1746607124209"])
    elif name == "de_dust2":
        by_key["UpperTunnel"] = {"zh": "B2", "en": places["UpperTunnel"]["en"]}
    elif name == "de_anubis":
        by_key["TSideUpper"] = {"zh": "匪二楼跳台", "en": "T Side Upper Drop"}
    keys = {r["id"] for r in radar["routes"]} | {k for b in radar["branches"] for k in b["steps"]}
    return {**places, **{k: by_key[k.removeprefix("via:")] for k in sorted(keys)}}
