"""Frozen callers of the unchanged GeographicLib 2.2 public GIS API."""
import math
import sys
from geographiclib.geodesic import Geodesic

def number(label, value, tolerance):
    if not math.isfinite(value):
        raise RuntimeError("expected finite result: " + label)
    print("N", label, type(value).__name__, repr(value), repr(tolerance))

def check(label, value, expected, tolerance):
    if not math.isfinite(value) or abs(value - expected) > tolerance:
        raise RuntimeError("upstream reference mismatch: " + label)

def result(label, values):
    keys = sorted(values)
    print("K", label, keys)
    for key in keys:
        value = values[key]
        if math.isnan(value):
            print("X", label + "." + key, type(value).__name__, "nan")
        elif not math.isfinite(value):
            print("X", label + "." + key, type(value).__name__, repr(value))
        else:
            tolerance = 1e-12
            if key in ("s12", "m12"):
                tolerance = 1e-7
            elif key in ("M12", "M21"):
                tolerance = 1e-14
            elif key == "S12":
                tolerance = 0.1
            number(label + "." + key, value, tolerance)

def inverse():
    # GeodSolve0 public reference.
    inv = Geodesic.WGS84.Inverse(40.6, -73.8, 49.01666667, 2.55)
    result("inverse-standard", inv)
    check("azi1", inv["azi1"], 53.47022, 0.5e-5)
    check("azi2", inv["azi2"], 111.59367, 0.5e-5)
    check("distance", inv["s12"], 5853226, 0.5)
    # First original GeodesicTest reference, full output mask.
    full = Geodesic.WGS84.Inverse(35.60777, -139.44815, -11.17491, -69.95921,
                                  Geodesic.ALL | Geodesic.LONG_UNROLL)
    result("inverse-full", full)
    check("full-distance", full["s12"], 8935244.5604818305, 1e-8)
    check("full-reduced", full["m12"], 6273170.2055303837, 1e-8)
    check("full-area", full["S12"], 12841384694976.432, 0.1)

def direct():
    # GeodSolve1 and GeodesicTest first original reference.
    direct = Geodesic.WGS84.Direct(40.63972222, -73.77888889, 53.5, 5850e3)
    result("direct-standard", direct)
    check("direct-lat", direct["lat2"], 49.01467, 0.5e-5)
    check("direct-lon", direct["lon2"], 2.56106, 0.5e-5)
    check("direct-azi", direct["azi2"], 111.62947, 0.5e-5)
    full = Geodesic.WGS84.Direct(35.60777, -139.44815, 111.098748429560326,
                                 8935244.5604818305, Geodesic.ALL | Geodesic.LONG_UNROLL)
    result("direct-full", full)
    check("full-lat", full["lat2"], -11.17491, 1e-13)
    check("full-lon", full["lon2"], -69.95921, 1e-13)
    check("full-area", full["S12"], 12841384694976.432, 0.1)

def edges():
    # New 2.2 near-antipodal equatorial regression, GeodSolve102.
    inv = Geodesic.WGS84.Inverse(0, 0, 1e-17, 179.3964850945431)
    result("near-antipodal", inv)
    check("near-antipodal-distance", inv["s12"], 19970325.37082763, 0.5e-8)
    inv = Geodesic.WGS84.Inverse(0, 0, 1e-17, 179.396486)
    result("near-antipodal-second", inv)
    check("near-antipodal-second-distance", inv["s12"], 19970325.47162263, 0.5e-8)
    equator = Geodesic.WGS84.Inverse(0, 0, 0, 1)
    result("equator", equator)
    check("equatorial-distance", equator["s12"], 111319.49079327357, 1e-7)
    # GeodSolve73 pole traversal, including exact zero sign.
    pole = Geodesic.WGS84.Direct(90, 10, 180, -1e6)
    result("pole", pole)
    check("pole-lat", pole["lat2"], 81.04623, 0.5e-5)
    check("pole-lon", pole["lon2"], -170, 0.5e-5)
    check("pole-azi", pole["azi2"], 0, 0.5e-5)
    sign = math.copysign(1, pole["azi2"]) > 0
    print("control pole-azi-positive", sign)
    if not sign:
        raise RuntimeError("incorrect zero sign")

def line():
    # GeodSolve71, real DirectLine state and Position query.
    line_obj = Geodesic.WGS84.DirectLine(1, 2, 45, 1e7)
    number("line.s13", line_obj.s13, 1e-7)
    check("line-s13", line_obj.s13, 1e7, 1e-7)
    middle = line_obj.Position(0.5 * line_obj.s13, Geodesic.STANDARD | Geodesic.LONG_UNROLL)
    result("line-mid", middle)
    check("line-lat", middle["lat2"], 30.92625, 0.5e-5)
    check("line-lon", middle["lon2"], 37.54640, 0.5e-5)
    check("line-azi", middle["azi2"], 55.43104, 0.5e-5)

def polygon():
    # Planimeter0 north polar polygon and its signed reverse.
    poly = Geodesic.WGS84.Polygon(False)
    for lat, lon in [(89, 0), (89, 90), (89, 180), (89, 270)]:
        poly.AddPoint(lat, lon)
    count, perimeter, area = poly.Compute(False, True)
    print("control polygon-count", count)
    number("polygon.perimeter", perimeter, 1e-5)
    number("polygon.area", area, 0.1)
    if count != 4:
        raise RuntimeError("incorrect polygon vertex count")
    check("polygon-perimeter", perimeter, 631819.8745, 1e-4)
    check("polygon-area", area, 24952305678.0, 1)
    reverse_count, reverse_perimeter, reverse_area = poly.Compute(True, True)
    print("control polygon-reverse-count", reverse_count)
    number("polygon.reverse-perimeter", reverse_perimeter, 1e-5)
    number("polygon.reverse-area", reverse_area, 0.1)
    check("reverse-area", reverse_area, -area, 1e-6)
    if reverse_count != count:
        raise RuntimeError("incorrect reverse vertex count")
    # Planimeter0 open polyline, exact no-area category.
    path = Geodesic.WGS84.Polygon(True)
    for lat, lon in [(90, 0), (0, 0), (0, 90)]:
        path.AddPoint(lat, lon)
    count, perimeter, area = path.Compute(False, True)
    print("control polyline-count", count)
    number("polyline.perimeter", perimeter, 1e-5)
    print("control polyline-area-nan", math.isnan(area))
    if count != 3 or not math.isnan(area):
        raise RuntimeError("incorrect polyline category")
    check("polyline-perimeter", perimeter, 20020719, 1)

def controls():
    masked = Geodesic.WGS84.Inverse(0, 0, 0, 1, Geodesic.DISTANCE)
    result("distance-only", masked)
    flags = ("s12" in masked, "azi1" in masked, "azi2" in masked, "S12" in masked)
    print("control output-mask", flags)
    if flags != (True, False, False, False):
        raise RuntimeError("incorrect output mask")
    invalid = Geodesic.WGS84.Inverse(0, 0, 1, math.nan)
    result("invalid-coordinate", invalid)
    flags = (math.isnan(invalid["s12"]), math.isnan(invalid["azi1"]), math.isnan(invalid["azi2"]))
    print("control invalid-coordinate", flags)
    if flags != (True, True, True):
        raise RuntimeError("incorrect invalid coordinate category")
    try:
        Geodesic(-1, 0)
    except ValueError as exc:
        print("control invalid-ellipsoid", type(exc).__name__, str(exc))
        if str(exc) != "Equatorial radius is not positive":
            raise RuntimeError("incorrect invalid ellipse exception")
    else:
        raise RuntimeError("invalid ellipsoid accepted")

mode = sys.argv[1]
if mode == "inverse":
    inverse()
elif mode == "direct":
    direct()
elif mode == "edges":
    edges()
elif mode == "line":
    line()
elif mode == "polygon":
    polygon()
elif mode == "controls":
    controls()
else:
    raise RuntimeError("unknown fixture mode")
print("finished geographiclib-" + mode)
