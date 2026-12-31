"""Existing public math Real conversion diagnostic; no candidate product."""
import math
import sys

events = []
sentinel = TypeError("user TypeError unchanged")

class UserResult:
    def __repr__(self):
        events.append("unexpected-repr")
        return "UserResult()"

class VeryLongReturnedTypeNameThatExceedsFiftyAsciiCharactersForExactCPythonDiagnostic:
    pass

class BaseFloat:
    def __init__(self, tag, value):
        self.tag = tag
        self.value = value
    def __float__(self):
        events.append("float-" + self.tag)
        return self.value
    def __index__(self):
        events.append("unexpected-index-" + self.tag)
        return 4

class DerivedFloat(BaseFloat):
    pass

class VeryLongReceiverTypeNameThatExceedsFiftyAsciiCharactersForExactCPythonDiagnostic(BaseFloat):
    pass

class ReceiverAlias(BaseFloat):
    pass

Alias = ReceiverAlias

class IndexOnly:
    def __init__(self, tag, value):
        self.tag = tag
        self.value = value
    def __index__(self):
        events.append("index-" + self.tag)
        return self.value

class RaisedFloat:
    def __float__(self):
        events.append("raised-float")
        raise sentinel
    def __index__(self):
        events.append("unexpected-index")
        return 4

class RaisedIndex:
    def __index__(self):
        events.append("raised-index")
        raise sentinel

class NoReal:
    def __repr__(self):
        events.append("unexpected-repr")
        return "NoReal()"

def outcome(label, value):
    print("ok", label, type(value).__name__, repr(value))

def exception(label, exc):
    print("error", label, type(exc).__name__, str(exc), "same", exc is sentinel)

def direct(name, x):
    if name == "sqrt":
        return math.sqrt(x)
    if name == "sin":
        return math.sin(x)
    if name == "log":
        return math.log(x)
    if name == "floor":
        return math.floor(x)
    if name == "ceil":
        return math.ceil(x)
    if name == "fabs":
        return math.fabs(x)
    raise ValueError("bad test API")

def one(name, tag, x, saved):
    events.clear()
    label = name + "-" + tag + ("-saved" if saved else "-direct")
    try:
        if saved:
            function = getattr(math, name)
            result = function(x)
        else:
            result = direct(name, x)
        outcome(label, result)
    except Exception as exc:
        exception(label, exc)
    print("events", label, repr(events))

def two(name, tag, x, y, saved):
    events.clear()
    label = name + "-" + tag + ("-saved" if saved else "-direct")
    try:
        if saved:
            function = getattr(math, name)
            result = function(x, y)
        elif name == "pow":
            result = math.pow(x, y)
        else:
            result = math.log(x, y)
        outcome(label, result)
    except Exception as exc:
        exception(label, exc)
    print("events", label, repr(events))

def core():
    for saved in (False, True):
        for name in ("sqrt", "sin", "log", "floor", "ceil", "fabs"):
            for tag, x in [
                ("validfloat", BaseFloat("valid", 4.0)),
                ("validindex", IndexOnly("valid", 4)),
                ("badint", BaseFloat("bad", 4)),
                ("badbool", BaseFloat("bad", True)),
                ("badnone", BaseFloat("bad", None)),
                ("badstr", BaseFloat("bad", "4")),
                ("baduserresult", BaseFloat("bad", UserResult())),
                ("badindex", IndexOnly("bad", 4.0)),
                ("badindexuserresult", IndexOnly("bad", UserResult())),
                ("raisedfloat", RaisedFloat()),
                ("raisedindex", RaisedIndex()),
                ("derived", DerivedFloat("derived", 4)),
                ("alias", Alias("alias", 4)),
                ("longreceiver", VeryLongReceiverTypeNameThatExceedsFiftyAsciiCharactersForExactCPythonDiagnostic("long", 4)),
                ("longresult", BaseFloat("long", VeryLongReturnedTypeNameThatExceedsFiftyAsciiCharactersForExactCPythonDiagnostic())),
                ("noreal", NoReal()),
                ("int", 4), ("bool", True), ("none", None), ("text", "4"),
                ("hugeint", 10**400), ("complex", 1j),
            ]:
                one(name, tag, x, saved)
        for name in ("pow", "log"):
            for tag, x, y in [
                ("left-right", BaseFloat("left", 4.0), IndexOnly("right", 2)),
                ("badleft", DerivedFloat("left", 4), IndexOnly("right", 2)),
                ("badright", BaseFloat("left", 4.0), BaseFloat("right", 2)),
                ("raisedleft", RaisedFloat(), IndexOnly("right", 2)),
                ("raisedright", BaseFloat("left", 4.0), RaisedIndex()),
                ("badindexleft", IndexOnly("left", 4.0), IndexOnly("right", 2)),
                ("badindexright", BaseFloat("left", 4.0), IndexOnly("right", 2.0)),
            ]:
                two(name, tag, x, y, saved)

def methods():
    # A method call itself returns its arbitrary result; conversion validation
    # belongs only to math's Real contract, not to a bound-method callback.
    base = BaseFloat("manual", 4)
    child = DerivedFloat("child", 4)
    for tag, x in [("base", base), ("child", child)]:
        for saved in (False, True):
            events.clear()
            label = tag + ("-saved" if saved else "-direct")
            try:
                if saved:
                    callback = x.__float__
                    result = callback()
                else:
                    result = x.__float__()
                outcome(label, result)
            except Exception as exc:
                exception(label, exc)
            print("events", label, repr(events))
    for tag, x in [("base-name", base), ("child-name", child), ("alias-name", Alias("alias", 4))]:
        outcome(tag, type(x).__name__)
    for saved in (False, True):
        events.clear()
        label = "manual-raised" + ("-saved" if saved else "-direct")
        try:
            x = RaisedFloat()
            if saved:
                callback = x.__float__
                result = callback()
            else:
                result = x.__float__()
            outcome(label, result)
        except Exception as exc:
            exception(label, exc)
        print("events", label, repr(events))

group = sys.argv[1]
if group == "core":
    core()
elif group == "methods":
    methods()
else:
    raise ValueError("bad group")
print("finished", group)
