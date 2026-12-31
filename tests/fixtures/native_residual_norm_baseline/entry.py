"""Frozen ordinary IEEE residual and Euclidean norm API observations."""
import math
import sys

events = []
sentinel = TypeError("callback sentinel")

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
        raise sentinel

def emit(label, value):
    print("num", label, type(value).__name__, repr(value))

def error(label, exc):
    print("error", label, type(exc).__name__, str(exc), "same", exc is sentinel)

def calln(f, args):
    # All public calls have statically written argument positions; no runtime star.
    n = len(args)
    if n == 0:
        return f()
    elif n == 1:
        return f(args[0])
    elif n == 2:
        return f(args[0], args[1])
    elif n == 3:
        return f(args[0], args[1], args[2])
    elif n == 4:
        return f(args[0], args[1], args[2], args[3])
    elif n == 5:
        return f(args[0], args[1], args[2], args[3], args[4])
    elif n == 8:
        return f(args[0], args[1], args[2], args[3], args[4], args[5], args[6], args[7])
    elif n == 16:
        return f(args[0], args[1], args[2], args[3], args[4], args[5], args[6], args[7], args[8], args[9], args[10], args[11], args[12], args[13], args[14], args[15])
    elif n == 17:
        return f(args[0], args[1], args[2], args[3], args[4], args[5], args[6], args[7], args[8], args[9], args[10], args[11], args[12], args[13], args[14], args[15], args[16])
    elif n == 32:
        return f(args[0], args[1], args[2], args[3], args[4], args[5], args[6], args[7], args[8], args[9], args[10], args[11], args[12], args[13], args[14], args[15], args[16], args[17], args[18], args[19], args[20], args[21], args[22], args[23], args[24], args[25], args[26], args[27], args[28], args[29], args[30], args[31])
    raise ValueError("unexpected test arity")

def run(name, tag, args, log_events=False):
    label = name + "-" + tag
    events.clear()
    try:
        emit(label, calln(getattr(math, name), args))
    except Exception as exc:
        error(label, exc)
    if log_events:
        print("events", label, repr(events))

def residuals():
    tiny = 5e-324
    largest = 1.7976931348623157e308
    normal = 2.2250738585072014e-308
    pairs = [
        ("p0p2", 0.0, 2.0), ("n0p2", -0.0, 2.0),
        ("p0n2", 0.0, -2.0), ("n0n2", -0.0, -2.0),
        ("p4p2", 4.0, 2.0), ("n4p2", -4.0, 2.0),
        ("p4n2", 4.0, -2.0), ("n4n2", -4.0, -2.0),
        ("tie1", 1.0, 2.0), ("tie3", 3.0, 2.0),
        ("tie5", 5.0, 2.0), ("tie7", 7.0, 2.0),
        ("ntie1", -1.0, 2.0), ("ntie3", -3.0, 2.0),
        ("ntie5", -5.0, 2.0), ("ntie7", -7.0, 2.0),
        ("ties-n-divisor", 3.0, -2.0), ("ntie-n-divisor", -3.0, -2.0),
        ("belowhalf", 0.9999999999999999, 2.0), ("abovehalf", 1.0000000000000002, 2.0),
        ("belowthree", 2.9999999999999996, 2.0), ("abovethree", 3.0000000000000004, 2.0),
        ("ordinary", 5.3, 2.0), ("negative", -5.3, 2.0), ("negdiv", 5.3, -2.0),
        ("sub-sub", tiny, 2*tiny), ("sub3-sub2", 3*tiny, 2*tiny),
        ("sub5-sub2", 5*tiny, 2*tiny), ("nsub3-sub2", -3*tiny, 2*tiny),
        ("sub2-sub3", 2*tiny, 3*tiny), ("sub1-sub3", tiny, 3*tiny),
        ("sub1-normal", tiny, normal), ("normal-sub3", normal, 3*tiny),
        ("normal-nsub3", -normal, 3*tiny), ("one-sub3", 1.0, 3*tiny),
        ("large-sub3", largest, 3*tiny), ("large-sub", largest, tiny),
        ("nlarge-sub", -largest, tiny), ("large-normal", largest, normal),
        ("large-3", largest, 3.0), ("nlarge-3", -largest, 3.0),
        ("large-tenth", largest, 0.1), ("near-large", largest, 8.988465674311579e307),
        ("large-itself", largest, largest), ("neg-large-itself", -largest, largest),
        ("large-quotient", 9007199254740992.0, 3.0),
        ("decimal-tiny", 1e-100, 1e100), ("decimal-huge", 1e100, 1e-100),
        ("p1p0", 1.0, 0.0), ("p1n0", 1.0, -0.0), ("p0p0", 0.0, 0.0),
        ("n0n0", -0.0, -0.0), ("inf-one", math.inf, 1.0),
        ("ninf-one", -math.inf, 1.0), ("inf-inf", math.inf, math.inf),
        ("inf-ninf", math.inf, -math.inf), ("finite-inf", 3.0, math.inf),
        ("finite-ninf", -3.0, -math.inf), ("nzero-inf", -0.0, math.inf),
        ("nan-one", math.nan, 1.0), ("one-nan", 1.0, math.nan),
        ("nan-zero", math.nan, 0.0), ("inf-nan", math.inf, math.nan),
        ("nan-inf", math.nan, math.inf), ("nan-nan", math.nan, math.nan),
    ]
    for name in ("remainder", "fmod"):
        for tag, x, y in pairs:
            run(name, tag, (x, y))

def norms():
    tiny = 5e-324
    largest = 1.7976931348623157e308
    normal = 2.2250738585072014e-308
    cases = [
        ("empty", ()), ("one-zero", (0.0,)), ("one-negzero", (-0.0,)),
        ("one-neg", (-3.0,)), ("one-sub", (tiny,)), ("one-largest", (largest,)),
        ("one-inf", (math.inf,)), ("one-ninf", (-math.inf,)), ("one-nan", (math.nan,)),
        ("zero-pair", (-0.0, 0.0)), ("three-four", (3.0, 4.0)),
        ("negative-three-four", (-3.0, -4.0)), ("one-one", (1.0, 1.0)),
        ("one-one-one", (1.0, 1.0, 1.0)), ("nontrivial3", (0.1, -0.3, 0.7)),
        ("nontrivial4", (1.3, -0.7, 0.2, 6.9)),
        ("tiny-pair", (tiny, tiny)), ("tiny-triple", (tiny, tiny, tiny)),
        ("tiny-three-four", (3*tiny, 4*tiny)),
        ("normal-pair", (normal, normal)), ("normal-sub", (normal, tiny)),
        ("underflow-ordinary", (3e-300, 4e-300)), ("overflow-ordinary", (3e300, 4e300)),
        ("huge-mixed", (largest, tiny)), ("overflow-max", (largest, largest)),
        ("large-not-overflow", (1e308, 1e308)), ("inf-nan", (math.inf, math.nan)),
        ("nan-inf", (math.nan, -math.inf)), ("nan-finite", (math.nan, 1.0)),
        ("finite-nan", (1.0, math.nan)), ("inf-nan-finite", (math.inf, math.nan, 1.0)),
        ("scalar-int", (3,)), ("bools", (True, False, True)),
        ("loss-of-low-terms", (1.0, 1e-8, 1e-8, 1e-8, 1e-8)),
        ("wide-ratio", (1e150, 1e140, 1e100, 1e-100, 1e-150)),
        ("eight", (0.2, 0.4, 0.7, -2.9, 1.2, 4.3, 0.6, 0.8)),
        ("eight-reversed", (0.8, 0.6, 4.3, 1.2, -2.9, 0.7, 0.4, 0.2)),
        ("sixteen", (1., 2., 3., 4., 5., 6., 7., 8., 9., 10., 11., 12., 13., 14., 15., 16.)),
        ("seventeen", (1., 2., 3., 4., 5., 6., 7., 8., 9., 10., 11., 12., 13., 14., 15., 16., 17.)),
        ("sixteen-sub", (tiny,)*16),
        ("seventeen-sub", (tiny,)*17),
        ("thirtytwo", (1.0,)*32),
        ("thirtytwo-unequal", (1e-8,)*16 + (1.0,)*16),
    ]
    for tag, args in cases:
        run("hypot", tag, args)

def binding(name):
    for tag in ("empty", "one", "extra", "keyword", "keyword-before-callback", "tuple"):
        label = name + "-bind-" + tag
        events.clear()
        try:
            f = getattr(math, name)
            if tag == "empty":
                result = f()
            elif tag == "one":
                result = f(3)
            elif tag == "extra":
                result = f(3, 4, 12)
            elif tag == "keyword":
                result = f(x=3, y=4)
            elif tag == "keyword-before-callback":
                result = f(FloatValue("should-not-run", 3.0), y=4)
            else:
                result = f((3, 4))
            emit(label, result)
        except Exception as exc:
            error(label, exc)
        print("events", label, repr(events))

def protocols():
    for name in ("remainder", "fmod"):
        for tag, args in [
            ("intbool", (3, True)), ("huge-first", (10**400, 1.0)),
            ("huge-second", (1.0, 10**400)), ("text", ("3", 2.0)),
            ("none", (3.0, None)), ("complex", (3.0, 1j)),
            ("callbacks", (FloatValue("left", 3.0), IndexValue("right", 2))),
            ("bad-float-first", (FloatValue("bad", 3), IndexValue("right", 2))),
            ("bad-index-second", (FloatValue("left", 3.0), IndexValue("bad", 2.0))),
            ("raised-first", (Raised(), IndexValue("right", 2))),
            ("raised-second", (FloatValue("left", 3.0), Raised())),
            ("nan-then-raise", (math.nan, Raised())),
            ("inf-then-raise", (math.inf, Raised())),
            ("zero-then-bad", (0.0, FloatValue("bad", 2))),
        ]:
            run(name, tag, args, True)
        binding(name)
    for tag, args in [
        ("valid-callbacks", (FloatValue("a", 3.0), IndexValue("b", 4), FloatValue("c", 12.0))),
        ("inf-then-callback", (math.inf, FloatValue("later", 2.0))),
        ("nan-then-callback", (math.nan, FloatValue("later", 2.0))),
        ("inf-nan-callback", (math.inf, math.nan, FloatValue("later", 2.0))),
        ("inf-then-raise", (math.inf, Raised(), FloatValue("never", 2.0))),
        ("nan-then-raise", (math.nan, Raised(), FloatValue("never", 2.0))),
        ("badfloat-first", (FloatValue("bad", 3), IndexValue("never", 4))),
        ("badfloat-middle", (FloatValue("first", 3.0), FloatValue("bad", 4), FloatValue("never", 2.0))),
        ("badindex-middle", (FloatValue("first", 3.0), IndexValue("bad", 4.0), FloatValue("never", 2.0))),
        ("hugeint-after-inf", (math.inf, 10**400, FloatValue("never", 2.0))),
        ("text", ("3",)), ("none", (None,)), ("complex", (1j,)),
        ("tuple", ((3, 4),)), ("empty-list", ([],)),
    ]:
        run("hypot", tag, args, True)
    binding("hypot")

def controls():
    for name in ("gcd", "lcm"):
        for tag, args in [
            ("empty", ()), ("one", (-6,)), ("three", (6, 9, 12)),
            ("sixteen", (2,)*16), ("seventeen", (2,)*17),
            ("index-callbacks", (IndexValue("first", 6), IndexValue("second", 9))),
            ("invalid-index", (IndexValue("first", 6), IndexValue("bad", 9.0))),
            ("tuple", ((6, 9),)),
        ]:
            run(name, tag, args, True)
        binding(name)
    for name, tag, args in [
        ("pow", "finite", (2.0, 3.0)), ("pow", "domain", (-1.0, 0.5)),
        ("pow", "callbacks", (FloatValue("first", 2.0), IndexValue("second", 3))),
        ("sin", "negativezero", (-0.0,)), ("sin", "inf", (math.inf,)),
        ("sqrt", "hugeint", (10**400,)), ("sqrt", "badfloat", (FloatValue("bad", 4),)),
        ("sqrt", "raised", (Raised(),)), ("sqrt", "tuple", ((3, 4),)),
    ]:
        run(name, tag, args, True)

group = sys.argv[1]
if group == "residuals":
    residuals()
elif group == "norms":
    norms()
elif group == "protocols":
    protocols()
elif group == "controls":
    controls()
else:
    raise ValueError("bad group")
print("finished", group)
