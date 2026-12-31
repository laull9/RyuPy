# Canonical root slots and old exact primitive public repr, without provider or subclass execution.
def direct_int(value):
    return int.__repr__(value)
def save_int(value):
    descriptor = int.__repr__
    return descriptor(value)
def direct_float(value):
    return float.__repr__(value)
def save_float(value):
    descriptor = float.__repr__
    return descriptor(value)

def root_value(group, label, route, call, value):
    try:
        result = call(value)
    except (AttributeError, TypeError) as error:
        print("root-value", group, label, route, "error", type(error).__name__, str(error))
    else:
        print("root-value", group, label, route, "value", type(result).__name__, result)

for label, number in (
    ("zero", 0), ("one", 1), ("negative", -42), ("i32min", -(1 << 31)),
    ("i32max", (1 << 31) - 1), ("i64min", -(1 << 63)),
    ("i64max", (1 << 63) - 1), ("wide", (1 << 128) + 7),
    ("negativewide", -(1 << 256) + 11),
    ("bool-true", True), ("bool-false", False),
):
    print("public-repr", "int-or-bool", label, repr(number))
    root_value("int", label, "direct", direct_int, number)
    root_value("int", label, "saved", save_int, number)
for label, number in (
    ("ordinary", 1.25), ("negative", -2.5), ("positivezero", 0.0),
    ("negativezero", -0.0), ("lowfixed", 1e-4), ("lowexp", 1e-5),
    ("highfixed", 1e15), ("highexp", 1e16), ("roundtrip", 0.1 + 0.2),
    ("subnormal", 5e-324), ("normalmin", 2.2250738585072014e-308),
    ("max", 1.7976931348623157e308),
    ("inf", float("inf")), ("negativeinf", float("-inf")), ("nan", float("nan")),
):
    print("public-repr", "float", label, repr(number))
    root_value("float", label, "direct", direct_float, number)
    root_value("float", label, "saved", save_float, number)

def metadata(label, root, value):
    try:
        descriptor = root.__repr__
        again = root.__repr__
        bound = descriptor.__get__(value, type(value))
        print("metadata", label, type(descriptor).__name__, descriptor is again,
              descriptor.__objclass__ is root, descriptor.__name__, descriptor.__qualname__,
              descriptor.__get__(None, root) is descriptor, type(bound).__name__,
              bound.__objclass__ is root, bound.__self__ is value, bound.__name__,
              bound.__qualname__, bound())
    except (AttributeError, TypeError) as error:
        print("metadata", label, "error", type(error).__name__, str(error))

metadata("int", int, 123456)
metadata("bool-through-int", int, True)
metadata("float", float, -0.0)

def attempt(label, call, *args):
    try:
        result = call(*args)
    except (AttributeError, TypeError) as error:
        print("binding", label, type(error).__name__, str(error))
    else:
        print("binding", label, "value", result)

def missing(root):
    return root.__repr__()
def wrong(root, value):
    return root.__repr__(value)
def extra(root, value):
    return root.__repr__(value, 99)
def kw(root, value):
    return root.__repr__(value, extra=1)
def wrong_kw(root, value):
    return root.__repr__(value, extra=1)
def saved_missing(root):
    d = root.__repr__
    return d()
def saved_wrong(root, value):
    d = root.__repr__
    return d(value)
def get_wrong(root, value):
    return root.__repr__.__get__(value, root)
def get_none(root):
    return root.__repr__.__get__(None, None)
def bound_extra(root, value):
    d = root.__repr__.__get__(value, root)
    return d(99)
def bound_kw(root, value):
    d = root.__repr__.__get__(value, root)
    return d(extra=1)
def bound_other_owner(root, value):
    d = root.__repr__.__get__(value, str)
    return d()
for label, root, good, bad in (("int", int, 2, 2.0), ("float", float, 2.0, 2)):
    attempt(label + ":missing", missing, root)
    attempt(label + ":wrong", wrong, root, bad)
    attempt(label + ":extra", extra, root, good)
    attempt(label + ":kw", kw, root, good)
    attempt(label + ":wrong-before-kw", wrong_kw, root, bad)
    attempt(label + ":saved-missing", saved_missing, root)
    attempt(label + ":saved-wrong", saved_wrong, root, bad)
    attempt(label + ":get-wrong", get_wrong, root, bad)
    attempt(label + ":get-none", get_none, root)
    attempt(label + ":bound-extra", bound_extra, root, good)
    attempt(label + ":bound-kw", bound_kw, root, good)
    attempt(label + ":bound-other-owner", bound_other_owner, root, good)
attempt("float:bool-wrong", wrong, float, True)

def own_root_bool(value):
    return bool.__repr__(value)
def instance_direct(value):
    return value.__repr__()
attempt("held-bool-root", own_root_bool, True)
attempt("held-int-instance", instance_direct, 5)
attempt("held-float-instance", instance_direct, 1.5)
attempt("held-bool-instance", instance_direct, True)

# Ordinary Python object with conversion slots: not a real primitive receiver.
events = []
class Pretender:
    def __int__(self):
        events.append("int")
        return 5
    def __float__(self):
        events.append("float")
        return 5.0
    def __repr__(self):
        events.append("repr")
        return "pretender"
fake = Pretender()
attempt("wrong-user-int", wrong, int, fake)
attempt("wrong-user-float", wrong, float, fake)
assert events == []
print("ordinary-user-callbacks", events, repr(fake), events)
