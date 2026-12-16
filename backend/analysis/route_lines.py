"""六图进攻路线的雷达折线。仅供展示，不能用来判定选手来路。

1024 × 1024 原图像素，按行进方向取通道转折点。每个分岔或汇合点都切段，
同组共用段的楼层和折线完全一致，让前端按当前样本识别重合、独有部分。
"""

from analysis.radar import LOW, UP, Point


def _segment(*points: Point, floor=UP):
    return {"floor": floor, "line": list(points)}


def _branch(path, *segments, group=None):
    steps = path.split()
    return {"group": group or steps[-1], "steps": steps, "segments": list(segments)}


def _nuke(primary, routes):
    # 两处切层都保留同一投影点。斜坡下行后绕开中柱，由东侧进入 B。
    slope = (584, 360)
    primary["Ramp"]["segments"] = [
        _segment((540, 399), (549, 360), slope),
        _segment(slope, (597, 396), (613, 409), (613, 430), (590, 467), floor=LOW),
    ]
    stair, fork = (699, 759), (655, 644)
    routes.append({"id": "Secret", "site": "B", "segments": [
        _segment((618, 691), (645, 746), (667, 759), stair),
        _segment(stair, (713, 759), (713, 688), (655, 688), fork, floor=LOW),
    ]})

    # 下层东侧走廊北上，转入阶梯才到观测室。不能在隧道中途直接向西进 B。
    decon = [(522, 628), (522, 601), (556, 601)]
    window = [(680, 505), (680, 490), (617, 490)]
    primary["Decon"]["segments"] = [_segment(*decon, floor=LOW)]
    primary["Observation"]["segments"] = [_segment(*window, floor=LOW)]
    return [
        _branch("Outside Secret Decon", _segment(fork, (522, 644), *decon, floor=LOW),
                group="Secret"),
        _branch("Outside Secret Observation",
                _segment(fork, (655, 552), (680, 552), *window, floor=LOW), group="Secret"),
    ]


def _anubis(primary):
    # 桥下、匪梯、跳台三个汇合点。只知水下时从离目的地最近的汇合点起画。
    bridge, stairs, drop = (580, 596), (694, 596), (762, 527)
    from_bridge = _segment((515, 668), (515, 540), (580, 540), bridge)
    from_stairs = _segment((727, 712), (694, 679), stairs)
    from_upper = _segment((805, 630), (805, 540), (778, 540), drop)
    dark = _segment(bridge, (481, 596), (449, 613), (419, 613))
    main = _segment(drop, (762, 470), (818, 470))
    west = _segment(stairs, bridge)
    south = _segment(drop, (730, 541), stairs)
    north = _segment(stairs, (730, 541), drop)
    east = _segment(bridge, stairs)

    primary["Connector"]["segments"] = [_segment((419, 613), (419, 571), (360, 571), (360, 523))]
    primary["Main"]["segments"] = [_segment((818, 470), (845, 441), (845, 328), (808, 308))]
    primary["Bricks"]["segments"] = [_segment((408, 426), (351, 426), (351, 454), (363, 479))]
    primary["Heaven"]["segments"] = [_segment((713, 217), (733, 217), (733, 245), (757, 269))]
    return [
        _branch("Bridge MidDoors Canal Connector", from_bridge, dark),
        _branch("TStairs Canal Connector", from_stairs, west, dark),
        _branch("TSideUpper Canal Connector", from_upper, south, west, dark),
        _branch("Canal Connector", dark),
        _branch("Bridge MidDoors Canal Main", from_bridge, east, north, main),
        _branch("TStairs Canal Main", from_stairs, north, main),
        _branch("TSideUpper Canal Main", from_upper, main),
        _branch("Canal Main", main),
        _branch("Bridge Middle Walkway", _segment(
            (515, 662), (515, 523), (532, 487), (577, 478), (577, 400), (601, 377), (636, 377))),
        _branch("Walkway Heaven", _segment((635, 387), (686, 387), (686, 251), (713, 217))),
        _branch("Middle PalaceInterior Bricks", _segment(
            (581, 467), (581, 346), (518, 346), (496, 363), (496, 408), (472, 426), (408, 426))),
    ]


def _dust2(primary):
    # B1 与 B2 的两种走法方向相反，沿旋转楼梯转弯，避免穿过上下洞之间的墙。
    tunnel = [(184, 477), (248, 477), (286, 485), (309, 475), (316, 456),
              (316, 414), (466, 414)]
    primary["UpperTunnel"]["segments"] = [_segment(tunnel[0], (111, 455), (111, 300))]
    primary["ExtendedA"]["segments"] = [
        _segment((524, 414), (636, 414), (636, 188), (668, 136), (771, 136))]
    primary["Hole"]["segments"] = [_segment((322, 159), (298, 127), (213, 127))]
    middle = _segment(tunnel[-1], (524, 414))
    doors = _segment((475, 428), (475, 382), (464, 360), (449, 338), (447, 275))
    return [
        _branch("OutsideTunnel UpperTunnel", _segment((184, 689), tunnel[0])),
        _branch("Middle LowerTunnel TunnelStairs UpperTunnel",
                _segment((466, 567), *reversed(tunnel))),
        _branch("TopofMid ExtendedA", _segment((525, 637), (524, 414))),
        _branch("Middle ExtendedA", middle),
        _branch("UpperTunnel LowerTunnel Middle ExtendedA", _segment(*tunnel), middle),
        _branch("MidDoors BDoors", doors, _segment((447, 275), (418, 234))),
        _branch("MidDoors Hole", doors, _segment((447, 275), (443, 201), (411, 159), (322, 159))),
    ]


def _cache(primary):
    hall = _segment((541, 721), (541, 765), (458, 765))
    primary["BMain"]["segments"] = [_segment((458, 765), (446, 751), (446, 705), (380, 705))]
    return [
        _branch("OutsideB BHalls BMain", _segment((749, 712), (541, 721)), hall),
        _branch("Garage BHalls BMain", _segment((612, 554), (582, 612), (541, 655), (541, 721)), hall),
        _branch("BHalls BMain", hall),
        _branch("Mid Vents Checkers", _segment(
            (467, 534), (467, 606), (458, 616), (458, 649), (422, 649))),
        _branch("Mid Highway", _segment((481, 543), (335, 543), (335, 494))),
    ]


def _inferno(primary):
    junction = (710, 722)
    primary["TopofMid"]["segments"] = [_segment(junction, (710, 777), (804, 777))]
    primary["Apartments"]["segments"] = [_segment((806, 852), (806, 833), (838, 833), (838, 777))]
    return [
        _branch("Middle TopofMid", _segment((493, 683), (710, 683), junction)),
        _branch("BalconyApproach Boiler TopofMid", _segment((676, 873), (676, 722), junction)),
        _branch("BalconyApproach Apartments", _segment((676, 899), (676, 852), (806, 852))),
    ]


def add_lines(name, routes):
    """校准本次报告的一级折线，返回可按 steps 取用的扩展段。Mirage 只有一级。"""
    primary = {route["id"]: route for route in routes}
    if name == "de_nuke":
        return _nuke(primary, routes)
    build = {"de_anubis": _anubis, "de_dust2": _dust2, "de_cache": _cache, "de_inferno": _inferno}
    return build[name](primary) if name in build else []
