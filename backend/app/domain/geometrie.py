"""Contours de parcelles : projection, surface, position et recouvrement.

Un contour est une liste de polygones. Un polygone est une liste d'anneaux fermés : l'extérieur,
puis les trous. Les positions sont des flottants, les surfaces des nombres exacts.
"""

import math
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

Point = tuple[float, float]
Contour = Sequence[Sequence[Sequence[Point]]]

# Lambert-93 (EPSG:2154) : ellipsoïde GRS80, parallèles 44° et 49°, origine 46,5° N et 3° E.
_A = 6378137.0
_E = 0.0818191910428158
_X0, _Y0 = 700_000.0, 6_600_000.0


def _isometrique(latitude: float) -> float:
    s = _E * math.sin(latitude)
    return math.log(math.tan(math.pi / 4 + latitude / 2) * ((1 - s) / (1 + s)) ** (_E / 2))


def _parallele(latitude: float) -> float:
    return math.cos(latitude) / math.sqrt(1 - (_E * math.sin(latitude)) ** 2)


_P1, _P2, _P0 = math.radians(44), math.radians(49), math.radians(46.5)
_N = math.log(_parallele(_P2) / _parallele(_P1)) / (_isometrique(_P1) - _isometrique(_P2))
_C = _A * _parallele(_P1) / _N * math.exp(_N * _isometrique(_P1))
_YS = _Y0 + _C * math.exp(-_N * _isometrique(_P0))


def lambert93_vers_wgs84(x: float, y: float) -> Point:
    """Longitude et latitude en degrés."""
    dx, dy = x - _X0, _YS - y
    longitude = math.radians(3) + math.atan2(dx, dy) / _N
    isometrique = math.log(_C / math.hypot(dx, dy)) / _N
    latitude = 2 * math.atan(math.exp(isometrique)) - math.pi / 2
    for _ in range(8):
        s = _E * math.sin(latitude)
        facteur = ((1 + s) / (1 - s)) ** (_E / 2) * math.exp(isometrique)
        latitude = 2 * math.atan(facteur) - math.pi / 2
    return math.degrees(longitude), math.degrees(latitude)


def surface_m2(contour: Sequence[Sequence[Sequence[tuple[Decimal, Decimal]]]]) -> int:
    """Surface en mètres carrés entiers, trous déduits. Les coordonnées sont en mètres."""
    total = Decimal(0)
    for polygone in contour:
        for rang, anneau in enumerate(polygone):
            double = sum(
                (a[0] * b[1] - b[0] * a[1] for a, b in zip(anneau, anneau[1:], strict=False)),
                Decimal(0),
            )
            total += abs(double) / 2 * (-1 if rang else 1)
    return int(total.quantize(Decimal(1), ROUND_HALF_UP))


def aire_m2(contour: Contour) -> float:
    """Surface approchée d'un contour en degrés. Pour comparer, jamais pour enregistrer."""
    latitude = math.radians(contour[0][0][0][1])
    # Rayons de courbure de l'ellipsoïde à cette latitude.
    w = 1 - (_E * math.sin(latitude)) ** 2
    est = math.radians(1) * _A * math.cos(latitude) / math.sqrt(w)
    nord = math.radians(1) * _A * (1 - _E**2) / w**1.5
    x0, y0 = contour[0][0][0]
    total = 0.0
    for polygone in contour:
        for rang, anneau in enumerate(polygone):
            double = sum(
                (xa - x0) * (yb - y0) - (xb - x0) * (ya - y0)
                for (xa, ya), (xb, yb) in zip(anneau, anneau[1:], strict=False)
            )
            total += abs(double) / 2 * (-1 if rang else 1)
    return total * est * nord


def _dans_anneau(anneau: Sequence[Point], x: float, y: float) -> bool:
    dedans = False
    for (xa, ya), (xb, yb) in zip(anneau, anneau[1:], strict=False):
        if (ya > y) != (yb > y) and x < (xb - xa) * (y - ya) / (yb - ya) + xa:
            dedans = not dedans
    return dedans


def contient(contour: Contour, point: Point) -> bool:
    return any(
        _dans_anneau(exterieur, *point) and not any(_dans_anneau(trou, *point) for trou in trous)
        for exterieur, *trous in contour
    )


def _emprise(contour: Contour) -> tuple[float, float, float, float]:
    xs = [x for polygone in contour for x, _ in polygone[0]]
    ys = [y for polygone in contour for _, y in polygone[0]]
    return min(xs), min(ys), max(xs), max(ys)


def points_interieurs(contour: Contour, nombre: int = 100) -> list[Point]:
    """Au moins `nombre` points régulièrement répartis, sauf contour dégénéré."""
    x0, y0, x1, y1 = _emprise(contour)
    points: list[Point] = []
    for cote in (12, 24, 48, 96, 192):
        points = [
            (x, y)
            for i in range(cote)
            for j in range(cote)
            if contient(
                contour,
                (
                    x := x0 + (i + 0.5) * (x1 - x0) / cote,
                    y := y0 + (j + 0.5) * (y1 - y0) / cote,
                ),
            )
        ]
        if len(points) >= nombre:
            break
    return points


def part_commune(a: Contour, b: Contour) -> float:
    """Part de `a` couverte par `b`, de 0 à 1, à quelques centièmes près."""
    ax0, ay0, ax1, ay1 = _emprise(a)
    bx0, by0, bx1, by1 = _emprise(b)
    if ax1 < bx0 or bx1 < ax0 or ay1 < by0 or by1 < ay0:
        return 0.0
    points = points_interieurs(a)
    if not points:
        return 0.0
    return sum(contient(b, p) for p in points) / len(points)


def _distance_au_bord(contour: Contour, point: Point) -> float:
    # Un degré de longitude est plus court qu'un degré de latitude.
    echelle = math.cos(math.radians(point[1]))
    px, py = point[0] * echelle, point[1]
    distance = math.inf
    for polygone in contour:
        for anneau in polygone:
            for (xa, ya), (xb, yb) in zip(anneau, anneau[1:], strict=False):
                ax, dx, dy = xa * echelle, (xb - xa) * echelle, yb - ya
                longueur = dx * dx + dy * dy
                t = ((px - ax) * dx + (py - ya) * dy) / longueur if longueur else 0.0
                t = min(1.0, max(0.0, t))
                distance = min(distance, math.hypot(px - ax - t * dx, py - ya - t * dy))
    return distance


def point_representatif(contour: Contour) -> Point:
    """Un point nettement à l'intérieur, même pour une parcelle courbe ou trouée (degrés)."""
    points = points_interieurs(contour, 30)
    if not points:
        return contour[0][0][0]
    return max(points, key=lambda p: _distance_au_bord(contour, p))
