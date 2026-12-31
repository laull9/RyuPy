"""Independent existing unittest assertion/round diagnostic; no product or GIS runner."""
import math
import sys
import unittest

case = unittest.TestCase()
events = []
sentinel = ValueError("callback sentinel")

class ErrorCase(unittest.TestCase):
    failureException = ValueError

class Magnitude:
    def __abs__(self):
        events.append("abs")
        return 0.25

class Number:
    def __init__(self, tag, equal):
        self.tag = tag
        self.equal = equal
    def __eq__(self, other):
        events.append("eq-" + self.tag)
        return self.equal
    def __sub__(self, other):
        events.append("sub-" + self.tag)
        return Magnitude()
    def __repr__(self):
        events.append("repr-" + self.tag)
        return self.tag

class EqRaises:
    def __eq__(self, other):
        events.append("eq-raise")
        raise sentinel
    def __sub__(self, other):
        events.append("unexpected-sub")
        return 0.25

class SubRaises:
    def __eq__(self, other):
        events.append("eq-before-sub")
        return False
    def __sub__(self, other):
        events.append("sub-raise")
        raise sentinel

class AbsRaises:
    def __abs__(self):
        events.append("abs-raise")
        raise sentinel

class AbsOperand:
    def __eq__(self, other):
        events.append("eq-before-abs")
        return False
    def __sub__(self, other):
        events.append("sub-before-abs")
        return AbsRaises()

def emit(label, value):
    print("ok", label, type(value).__name__, repr(value))

def fail(label, exc):
    print("error", label, type(exc).__name__, str(exc), "same", exc is sentinel)

def invoke(f, a, b, mode, places, delta, msg):
    if mode == "default":
        return f(a, b)
    if mode == "places":
        return f(a, b, places=places)
    if mode == "delta":
        return f(a, b, delta=delta)
    if mode == "both":
        return f(a, b, places=places, delta=delta)
    if mode == "message":
        return f(a, b, msg=msg)
    if mode == "delta-message":
        return f(a, b, delta=delta, msg=msg)
    if mode == "positional":
        return f(a, b, places, msg, delta)
    if mode == "keywords":
        return f(first=a, second=b)
    raise ValueError("unknown mode")

def observe(name, tag, a, b, mode, places=None, delta=None, msg=None, log=False, obj=case):
    label = name + "-" + tag
    events.clear()
    try:
        function = getattr(obj, name)
        emit(label, invoke(function, a, b, mode, places, delta, msg))
    except Exception as exc:
        fail(label, exc)
    if log:
        print("events", label, repr(events))

def assertions():
    cases = [
        ("equal", 1.0, 1.0, "default", None, None, None),
        ("close-default", 1.00000001, 1.0, "default", None, None, None),
        ("far-default", 1.0000001, 1.0, "default", None, None, None),
        ("places0", 1.1, 1.0, "places", 0, None, None),
        ("places1", 1.1, 1.0, "places", 1, None, None),
        ("negative-places", 14, 10, "places", -1, None, None),
        ("negative-places-tie", 15, 10, "places", -1, None, None),
        ("negative-places-far", 16, 10, "places", -1, None, None),
        ("tiny-places16", 1e-17, 0.0, "places", 16, None, None),
        ("tiny-places17", 1e-17, 0.0, "places", 17, None, None),
        ("extreme-positive-places", 1e-100, 0.0, "places", 400, None, None),
        ("extreme-negative-places", 1.2, 0.0, "places", -400, None, None),
        ("delta-exact", 1.25, 1.0, "delta", None, 0.25, None),
        ("delta-less", 1.25, 1.0, "delta", None, 0.125, None),
        ("delta-more", 1.0, 1.25, "delta", None, 0.5, None),
        ("delta-negative-equal", 1.0, 1.0, "delta", None, -0.5, None),
        ("delta-negative-unequal", 1.0, 1.25, "delta", None, -0.5, None),
        ("delta-zero", 1.0, 1.25, "delta", None, 0.0, None),
        ("both-equal", 1, 1, "both", 7, 0.1, None),
        ("both-unequal", 1, 2, "both", 7, 0.1, None),
        ("both-nonnumeric-equal", "same", "same", "both", 7, 0.1, None),
        ("equal-text", "same", "same", "default", None, None, None),
        ("unequal-text", "a", "b", "default", None, None, None),
        ("none-equal", None, None, "default", None, None, None),
        ("invalid-delta", 1.0, 1.25, "delta", None, "bad", None),
        ("invalid-places", 1.0, 1.25, "places", "bad", None, None),
        ("zero-signs", -0.0, 0.0, "default", None, None, None),
        ("inf-equal", math.inf, math.inf, "default", None, None, None),
        ("inf-opposite", math.inf, -math.inf, "default", None, None, None),
        ("inf-delta", math.inf, 1.0, "delta", None, math.inf, None),
        ("nan-self", math.nan, math.nan, "default", None, None, None),
        ("nan-other", math.nan, 1.0, "delta", None, 0.5, None),
        ("finite-complex-places0", 0, 0.1+0.1j, "places", 0, None, None),
        ("finite-complex-places1", 0, 0.1+0.1j, "places", 1, None, None),
        ("finite-complex-delta", 0, 3+4j, "delta", None, 5.0, None),
        ("message", 1, 2, "message", None, None, "oops"),
        ("equal-message", 1, 1, "message", None, None, "oops"),
        ("delta-message", 1, 2, "delta-message", None, 0.5, "detail"),
        ("positional", 1, 2, "positional", None, 0.5, "positional"),
        ("keywords", 1, 2, "keywords", None, None, None),
    ]
    for name in ("assertAlmostEqual", "assertNotAlmostEqual"):
        for tag, a, b, mode, places, delta, msg in cases:
            observe(name, tag, a, b, mode, places, delta, msg)
        for direct_tag in ("direct-close", "direct-far"):
            label = name + "-" + direct_tag
            value = 1.00000001 if direct_tag == "direct-close" else 1.0000001
            try:
                if name == "assertAlmostEqual":
                    result = case.assertAlmostEqual(value, 1.0)
                else:
                    result = case.assertNotAlmostEqual(value, 1.0)
                emit(label, result)
            except Exception as exc:
                fail(label, exc)
        observe(name, "custom-failure", 1, 2 if name == "assertAlmostEqual" else 1, "message", msg="custom", obj=ErrorCase())
        for tag in ("zero-args", "one-arg", "extra", "unknown-keyword"):
            label = name + "-" + tag
            try:
                f = getattr(case, name)
                if tag == "zero-args":
                    result = f()
                elif tag == "one-arg":
                    result = f(1)
                elif tag == "extra":
                    result = f(1, 2, 7, None, None, 9)
                else:
                    result = f(1, 2, unknown=3)
                emit(label, result)
            except Exception as exc:
                fail(label, exc)

def callbacks():
    for name in ("assertAlmostEqual", "assertNotAlmostEqual"):
        for tag, a, b, mode, places, delta in [
            ("eq-true", Number("a", True), Number("b", False), "delta", None, 0.5),
            ("eq-false-pass-delta", Number("a", False), Number("b", False), "delta", None, 0.5),
            ("eq-false-fail-delta", Number("a", False), Number("b", False), "delta", None, 0.1),
            ("eq-false-places", Number("a", False), Number("b", False), "places", 0, None),
            ("conflict-true", Number("a", True), Number("b", False), "both", 7, 0.5),
            ("conflict-false", Number("a", False), Number("b", False), "both", 7, 0.5),
            ("eq-raises", EqRaises(), 1, "delta", None, 0.5),
            ("sub-raises", SubRaises(), 1, "delta", None, 0.5),
            ("abs-raises", AbsOperand(), 1, "delta", None, 0.5),
        ]:
            observe(name, tag, a, b, mode, places, delta, log=True)
    # Independent old numeric protocol operations, not an assertion emulation.
    for tag in ("equality", "difference", "abs", "delta-compare", "round", "raised-eq", "raised-sub", "raised-abs"):
        events.clear()
        try:
            if tag == "equality":
                result = Number("a", True) == Number("b", False)
            elif tag == "difference":
                result = type(Number("a", False) - Number("b", False)).__name__
            elif tag == "abs":
                result = abs(Number("a", False) - Number("b", False))
            elif tag == "delta-compare":
                result = abs(Number("a", False) - Number("b", False)) <= 0.5
            elif tag == "round":
                result = round(abs(Number("a", False) - Number("b", False)), 0)
            elif tag == "raised-eq":
                result = EqRaises() == 1
            elif tag == "raised-sub":
                result = SubRaises() - 1
            else:
                result = abs(AbsOperand() - 1)
            emit("control-" + tag, result)
        except Exception as exc:
            fail("control-" + tag, exc)
        print("events", "control-" + tag, repr(events))

def round_controls():
    for tag, x, digits in [
        ("banker-0", 0.5, 0), ("banker-1", 1.5, 0), ("negative-bank", -0.5, 0),
        ("binary-below-tie", 2.675, 2), ("negative-tie", -2.675, 2),
        ("positive-7", 0.00000001, 7), ("negative-7", -0.00000001, 7),
        ("tiny-16", 1e-17, 16), ("tiny-17", 1e-17, 17),
        ("tiny-400", 1e-100, 400), ("negative-400", 1.2, -400),
        ("negative-places-float", 12.5, -1), ("negative-places-int-even", 125, -1),
        ("negative-places-int-odd", 135, -1), ("bool", True, 2),
        ("signed-zero", -0.0, 7), ("nan-with-digits", math.nan, 7),
        ("inf-with-digits", math.inf, 7), ("nan-invalid-digits", math.nan, "bad"),
        ("invalid-digits", 1.0, "bad"), ("invalid-float-digits", 1.0, 1.5),
        ("huge-digits", 1.2, 10**400),
    ]:
        try:
            emit("round-" + tag, round(x, digits))
        except Exception as exc:
            fail("round-" + tag, exc)
    for tag, x in [("normal", 1.5), ("nan", math.nan), ("inf", math.inf)]:
        try:
            emit("round-single-" + tag, round(x))
        except Exception as exc:
            fail("round-single-" + tag, exc)

def controls():
    for tag in ("equal-ok", "equal-fail", "equal-message", "not-equal-fail", "true-fail",
                "false-fail", "is-fail", "isnone-ok", "custom-fail", "fail-message",
                "long-message-default", "format-method", "raises-identity"):
        try:
            if tag == "equal-ok":
                result = case.assertEqual(1, 1)
            elif tag == "equal-fail":
                result = case.assertEqual(1, 2)
            elif tag == "equal-message":
                result = case.assertEqual(1, 2, "oops")
            elif tag == "not-equal-fail":
                result = case.assertNotEqual(1, 1)
            elif tag == "true-fail":
                result = case.assertTrue(False, "oops")
            elif tag == "false-fail":
                result = case.assertFalse(True)
            elif tag == "is-fail":
                result = case.assertIs(1, None)
            elif tag == "isnone-ok":
                result = case.assertIsNone(None)
            elif tag == "custom-fail":
                result = ErrorCase().assertEqual(1, 2, "custom")
            elif tag == "fail-message":
                result = case.fail("oops")
            elif tag == "long-message-default":
                result = getattr(case, "longMessage", "absent")
            elif tag == "format-method":
                result = hasattr(case, "_formatMessage")
            else:
                with case.assertRaises(ValueError) as ctx:
                    raise sentinel
                result = ctx.exception is sentinel
            emit("control-" + tag, result)
        except Exception as exc:
            fail("control-" + tag, exc)

group = sys.argv[1]
if group == "assertions":
    assertions()
elif group == "callbacks":
    callbacks()
elif group == "round":
    round_controls()
elif group == "controls":
    controls()
else:
    raise ValueError("unknown group")
print("finished", group)
