"""按来源多边形做射线判定。网格只加速候选查找，不取整投影。"""

from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Shape:
    point: dict
    area: float
    edges: list

    def contains(self, u, v):
        inside = False
        for lo, hi, x, slope in self.edges:
            if lo <= v < hi and x + (v - lo) * slope > u:
                inside = not inside
        return inside


def index(points):
    cells = defaultdict(list)
    for point in points:
        polygon = point["polygon"]
        area = 0
        edges = []
        for (x, y), (a, b) in zip(polygon, polygon[1:] + polygon[:1]):
            area += x * b - y * a
            if y != b:
                edges.append((min(y, b), max(y, b), x if y < b else a, (a - x) / (b - y)))
        shape = Shape(point, abs(area) / 2, edges)
        xs, ys = zip(*polygon)
        for u in range(int(min(xs)) // 32, int(max(xs)) // 32 + 1):
            for v in range(int(min(ys)) // 32, int(max(ys)) // 32 + 1):
                floor = "lower" if str(point.get("floor")) == "2" else "upper"
                cells[u, v, floor].append(shape)
    for shapes in cells.values():
        shapes.sort(key=lambda shape: shape.area)
    return cells


def candidates(cells, u, v, floor):
    for shape in cells.get((int(u) // 32, int(v) // 32, floor), ()):
        if shape.contains(u, v):
            yield shape.point
