"""Frozen public math scalar API diagnostic; no fallback or patched library code."""
import math
import sys

unary_names = ("asin", "acos", "atan", "sinh", "cosh", "tanh",
               "asinh", "acosh", "atanh", "degrees", "radians")
binary_names = ("atan2", "copysign")
edge_values = [
    ("zero", 0.0), ("negzero", -0.0),
    ("sub", 5e-324), ("negsub", -5e-324),
    ("minnormal", 2.2250738585072014e-308),
    ("quarter", 0.25), ("negquarter", -0.25),
    ("nearone", 0.9999999999999999), ("negnearone", -0.9999999999999999),
    ("one", 1.0), ("negone", -1.0),
    ("aboveone", 1.0000000000000002), ("belownegone", -1.0000000000000002),
    ("two", 2.0), ("negtwo", -2.0),
    ("huge", 1.7976931348623157e308), ("neghuge", -1.7976931348623157e308),
    ("710", 710.0), ("neg710", -710.0), ("711", 711.0), ("neg711", -711.0),
    ("inf", math.inf), ("neginf", -math.inf), ("nan", math.nan),
]

def emit(label, value):
    print("num", label, type(value).__name__, repr(value))

def failure(label, exc):
    print("error", label, type(exc).__name__, str(exc))

def run_one(name, tag, value):
    label = name + "-" + tag
    try:
        emit(label, getattr(math, name)(value))
    except Exception as exc:
        failure(label, exc)

def run_two(name, tag, x, y):
    label = name + "-" + tag
    try:
        emit(label, getattr(math, name)(x, y))
    except Exception as exc:
        failure(label, exc)

def unary():
    for name in unary_names:
        for tag, value in edge_values:
            run_one(name, tag, value)

def binary():
    # Axes, all zero signs, all infinity quadrants, NaN in either slot,
    # subnormals, signed zero and actual signs of negative NaNs produced by copysign.
    pairs = [
        ("p0p0", 0.0, 0.0), ("n0p0", -0.0, 0.0),
        ("p0n0", 0.0, -0.0), ("n0n0", -0.0, -0.0),
        ("p0p1", 0.0, 1.0), ("n0p1", -0.0, 1.0),
        ("p0n1", 0.0, -1.0), ("n0n1", -0.0, -1.0),
        ("p1p0", 1.0, 0.0), ("n1p0", -1.0, 0.0),
        ("p1n0", 1.0, -0.0), ("n1n0", -1.0, -0.0),
        ("p1p1", 1.0, 1.0), ("n1p1", -1.0, 1.0),
        ("p1n1", 1.0, -1.0), ("n1n1", -1.0, -1.0),
        ("pinfpinf", math.inf, math.inf), ("ninfpinf", -math.inf, math.inf),
        ("pinfninf", math.inf, -math.inf), ("ninfninf", -math.inf, -math.inf),
        ("pinfp1", math.inf, 1.0), ("ninfp1", -math.inf, 1.0),
        ("p1pinf", 1.0, math.inf), ("n1pinf", -1.0, math.inf),
        ("p1ninf", 1.0, -math.inf), ("n1ninf", -1.0, -math.inf),
        ("p0ninf", 0.0, -math.inf), ("n0ninf", -0.0, -math.inf),
        ("nanp1", math.nan, 1.0), ("p1nan", 1.0, math.nan),
        ("nanninf", math.nan, -math.inf), ("pinfnan", math.inf, math.nan),
        ("nannan", math.nan, math.nan), ("p1negnan", 1.0, -math.nan),
        ("tiny", 5e-324, -5e-324), ("extreme", 1.7976931348623157e308, 5e-324),
        ("underflow", -5e-324, 1.7976931348623157e308), ("general", 0.3, -0.7),
    ]
    for name in binary_names:
        for tag, x, y in pairs:
            run_two(name, tag, x, y)
    for ytag, y in [("pos", 1.0), ("neg", -1.0), ("negzero", -0.0)]:
        label = "copysign-nan-result-sign-" + ytag
        try:
            emit(label, math.copysign(1.0, math.copysign(math.nan, y)))
        except Exception as exc:
            failure(label, exc)

events = []

class FloatValue:
    def __init__(self, tag, value):
        self.tag = tag
        self.value = value
    def __float__(self):
        events.append("float-" + self.tag)
        return self.value
    def __index__(self):
        events.append("unexpected-index-" + self.tag)
        return 1

class IndexValue:
    def __init__(self, tag, value):
        self.tag = tag
        self.value = value
    def __index__(self):
        events.append("index-" + self.tag)
        return self.value

class Raised:
    def __float__(self):
        events.append("raised")
        raise ValueError("callback sentinel")

def binding(name, arity):
    for tag in ("empty", "extra", "keyword"):
        label = name + "-bind-" + tag
        try:
            f = getattr(math, name)
            if tag == "empty":
                result = f()
            elif tag == "extra":
                if arity == 1:
                    result = f(0.25, 0.5)
                else:
                    result = f(0.25, 0.5, 0.75)
            else:
                if arity == 1:
                    result = f(x=0.25)
                else:
                    result = f(x=0.25, y=0.5)
            emit(label, result)
        except Exception as exc:
            failure(label, exc)

def protocols():
    for name in unary_names:
        for tag, value in [("int", 1), ("bool", True), ("hugeint", 10**400),
                           ("text", "0.25"), ("none", None), ("complex", 1j),
                           ("floatcallback", FloatValue("first", 1.0)),
                           ("indexcallback", IndexValue("first", 1)),
                           ("badfloat", FloatValue("bad", 1)),
                           ("badindex", IndexValue("bad", 1.0)),
                           ("raise", Raised())]:
            events.clear()
            run_one(name, tag, value)
            print("events", name + "-" + tag, repr(events))
        binding(name, 1)
    for name in binary_names:
        for tag, x, y in [("intbool", 1, True), ("hugefirst", 10**400, 1.0),
                          ("hugesecond", 1.0, 10**400), ("textfirst", "0.25", 1.0),
                          ("nonefirst", None, 1.0), ("complexsecond", 1.0, 1j),
                          ("callbacks", FloatValue("left", 0.25), IndexValue("right", 1)),
                          ("badleft", FloatValue("bad", 1), IndexValue("right", 1)),
                          ("badright", FloatValue("left", 0.25), IndexValue("bad", 1.0)),
                          ("raisedleft", Raised(), IndexValue("right", 1)),
                          ("raisedright", FloatValue("left", 0.25), Raised())]:
            events.clear()
            run_two(name, tag, x, y)
            print("events", name + "-" + tag, repr(events))
        binding(name, 2)

def old():
    for name in ("sin", "cos", "tan", "sqrt", "fabs", "exp"):
        for tag, value in [("zero", 0.0), ("negzero", -0.0), ("sub", 5e-324),
                           ("quarter", 0.25), ("negone", -1.0), ("huge", 1000.0),
                           ("inf", math.inf), ("neginf", -math.inf), ("nan", math.nan),
                           ("int", 1), ("text", "1"), ("hugeint", 10**400),
                           ("callback", FloatValue("old", 1.0)), ("raise", Raised())]:
            events.clear()
            run_one(name, tag, value)
            print("events", name + "-" + tag, repr(events))
        binding(name, 1)
    for tag, x, y in [("normal", 2.0, 3.0), ("domain", -1.0, 0.5),
                      ("nan", math.nan, 0.0), ("overflow", 1e308, 2.0),
                      ("callback", FloatValue("left", 2.0), IndexValue("right", 3))]:
        events.clear()
        run_two("pow", tag, x, y)
        print("events", "pow-" + tag, repr(events))
    binding("pow", 2)

group = sys.argv[1]
if group == "unary":
    unary()
elif group == "binary":
    binary()
elif group == "protocols":
    protocols()
elif group == "old":
    old()
else:
    raise ValueError("bad group")
print("finished", group)
