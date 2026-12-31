"""Synthetic bulk GIS route matrix, waypoint and coverage tile export.

Only public GeographicLib 2.2 APIs; upstream source is kept unchanged.
"""
from geographiclib.geodesic import Geodesic

def node(i):
    return ((i * 73) % 561 - 280) / 4, ((i * 257 + 11) % 1440 - 720) / 4

def export():
    geo = Geodesic.WGS84
    mask = Geodesic.STANDARD | Geodesic.LONG_UNROLL
    routes = 0
    tiles = 0
    for i in range(64):
        lat1, lon1 = node(i)
        for j in range(64):
            if i == j:
                continue
            lat2, lon2 = node(j)
            inverse = geo.Inverse(lat1, lon1, lat2, lon2)
            line = geo.DirectLine(lat1, lon1, inverse["azi1"], inverse["s12"])
            distance = line.s13
            first = line.Position(0.25 * distance, mask)
            middle = line.Position(0.5 * distance, mask)
            last = line.Position(0.75 * distance, mask)
            print("R", i, j, repr(inverse), repr(distance), repr(first), repr(middle), repr(last))
            routes += 1
    for i in range(64):
        lat, lon = node(i)
        polygon = geo.Polygon(False)
        polygon.AddPoint(lat - 0.125, lon - 0.125)
        polygon.AddPoint(lat - 0.125, lon + 0.125)
        polygon.AddPoint(lat + 0.125, lon + 0.125)
        polygon.AddPoint(lat + 0.125, lon - 0.125)
        count, perimeter, area = polygon.Compute(False, True)
        if count != 4:
            raise RuntimeError("incorrect tile vertex count")
        print("T", i, count, repr(perimeter), repr(area))
        tiles += 1
    if routes != 4032 or tiles != 64:
        raise RuntimeError("incorrect bulk work count")
    print("finished geographiclib-bulk", routes, tiles, routes * 5 + tiles * 6)

export()
