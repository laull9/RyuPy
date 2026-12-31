"""Synthetic bulk GIS route and coverage report; original public API order."""
import sys
from geographiclib.geodesic import Geodesic

def node(i):
    return ((i * 73) % 561 - 280) / 4, ((i * 257 + 11) % 1440 - 720) / 4

def export(n):
    if n != 32 and n != 64:
        raise RuntimeError("unexpected summary size")
    geo = Geodesic.WGS84
    mask = Geodesic.STANDARD | Geodesic.LONG_UNROLL
    routes = 0
    waypoints = 0
    tiles = 0
    total_distance = 0.0
    shortest = float("inf")
    longest = -float("inf")
    min_lat = float("inf")
    max_lat = -float("inf")
    min_lon = float("inf")
    max_lon = -float("inf")
    total_perimeter = 0.0
    total_area = 0.0
    for i in range(n):
        lat1, lon1 = node(i)
        for j in range(n):
            if i == j:
                continue
            lat2, lon2 = node(j)
            inverse = geo.Inverse(lat1, lon1, lat2, lon2)
            line = geo.DirectLine(lat1, lon1, inverse["azi1"], inverse["s12"])
            distance = line.s13
            first = line.Position(0.25 * distance, mask)
            middle = line.Position(0.5 * distance, mask)
            last = line.Position(0.75 * distance, mask)
            s12 = inverse["s12"]
            total_distance += s12
            shortest = min(shortest, s12)
            longest = max(longest, s12)
            for position in (first, middle, last):
                lat = position["lat2"]
                lon = position["lon2"]
                min_lat = min(min_lat, lat)
                max_lat = max(max_lat, lat)
                min_lon = min(min_lon, lon)
                max_lon = max(max_lon, lon)
                waypoints += 1
            routes += 1
    for i in range(n):
        lat, lon = node(i)
        polygon = geo.Polygon(False)
        polygon.AddPoint(lat - 0.125, lon - 0.125)
        polygon.AddPoint(lat - 0.125, lon + 0.125)
        polygon.AddPoint(lat + 0.125, lon + 0.125)
        polygon.AddPoint(lat + 0.125, lon - 0.125)
        count, perimeter, area = polygon.Compute(False, True)
        if count != 4:
            raise RuntimeError("incorrect tile vertex count")
        total_perimeter += perimeter
        total_area += area
        tiles += 1
    if routes != n * (n - 1) or waypoints != 3 * routes or tiles != n:
        raise RuntimeError("incorrect summary work count")
    print("routes", routes, total_distance, shortest, longest)
    print("waypoints", waypoints, min_lat, max_lat, min_lon, max_lon)
    print("tiles", tiles, total_perimeter, total_area)
    print("finished geographiclib-summary", n, routes, tiles, routes * 5 + tiles * 6)

export(int(sys.argv[1]))
