# Canonical primitive integer bit members: actual ordinary call/binding shapes.
def length_direct(value):
    return value.bit_length()

def length_saved(value):
    method = value.bit_length
    return method()

def length_root(value):
    return int.bit_length(value)

def length_root_saved(value):
    method = int.bit_length
    return method(value)

def count_direct(value):
    return value.bit_count()

def count_saved(value):
    method = value.bit_count
    return method()

def count_root(value):
    return int.bit_count(value)

def count_root_saved(value):
    method = int.bit_count
    return method(value)

def attempt(group, label, route, method, *args):
    try:
        result = method(*args)
    except (AttributeError, TypeError) as error:
        print(group, label, route, "error", type(error).__name__, str(error))
    else:
        print(group, label, route, "value", type(result).__name__, result)

for label, value in (
    ("zero", 0), ("one", 1), ("minusone", -1), ("plus13", 13), ("minus13", -13),
    ("i32min", -(1 << 31)), ("i32max", (1 << 31) - 1),
    ("i64min", -(1 << 63)), ("i64max", (1 << 63) - 1),
    ("i64overflow", 1 << 63), ("negativeoverflow", -(1 << 63) - 1),
    ("sparse", (1 << 256) | (1 << 128) | 1),
    ("negative-sparse", -((1 << 256) | (1 << 128) | 1)),
    ("dense", (1 << 257) - 1), ("negative-dense", -((1 << 257) - 1)),
    ("bool-false", False), ("bool-true", True),
):
    for route, method in (
        ("direct", length_direct), ("saved", length_saved),
        ("root", length_root), ("root-saved", length_root_saved),
    ):
        attempt("bit_length", label, route, method, value)
    for route, method in (
        ("direct", count_direct), ("saved", count_saved),
        ("root", count_root), ("root-saved", count_root_saved),
    ):
        attempt("bit_count", label, route, method, value)

def metadata(name, value):
    try:
        descriptor = getattr(int, name)
        bound = getattr(value, name)
        via_get = descriptor.__get__(value, type(value))
        print("metadata", name, type(value).__name__, type(descriptor).__name__,
              getattr(int, name) is descriptor, getattr(bool, name) is descriptor,
              descriptor.__objclass__ is int, descriptor.__name__, descriptor.__qualname__,
              descriptor.__get__(None, int) is descriptor, type(bound).__name__,
              bound.__self__ is value, bound.__name__, bound.__qualname__,
              via_get.__self__ is value, via_get(), bound())
    except (AttributeError, TypeError) as error:
        print("metadata", name, type(value).__name__, "error", type(error).__name__, str(error))

for name in ("bit_length", "bit_count"):
    for value in (123456, True, (1 << 256) | 7):
        metadata(name, value)

def root_missing(name):
    return getattr(int, name)()

def root_wrong(name, value):
    return getattr(int, name)(value)

def root_extra(name, value):
    return getattr(int, name)(value, 99)

def root_kw(name, value):
    return getattr(int, name)(value, extra=1)

def get_wrong(name, value):
    return getattr(int, name).__get__(value, int)

def get_none(name):
    return getattr(int, name).__get__(None, None)

def bound_extra(name, value):
    return getattr(value, name)(99)

def bound_kw(name, value):
    return getattr(value, name)(extra=1)

def length_direct_kw(value):
    return value.bit_length(extra=1)

def count_direct_kw(value):
    return value.bit_count(extra=1)

def length_root_kw(value):
    return int.bit_length(value, extra=1)

def count_root_kw(value):
    return int.bit_count(value, extra=1)

def float_own(name):
    return getattr(float, name)(1.5)

def float_instance(name):
    return getattr(1.5, name)()

for name, direct_kw, direct_root_kw in (
    ("bit_length", length_direct_kw, length_root_kw),
    ("bit_count", count_direct_kw, count_root_kw),
):
    attempt("binding", name, "missing", root_missing, name)
    attempt("binding", name, "wrong", root_wrong, name, 1.5)
    attempt("binding", name, "extra", root_extra, name, 7)
    attempt("binding", name, "kw", root_kw, name, 7)
    attempt("binding", name, "wrong-before-kw", root_kw, name, 1.5)
    attempt("binding", name, "get-wrong", get_wrong, name, 1.5)
    attempt("binding", name, "get-none", get_none, name)
    attempt("binding", name, "bound-extra", bound_extra, name, 7)
    attempt("binding", name, "bound-kw", bound_kw, name, 7)
    attempt("binding", name, "bool-bound-extra", bound_extra, name, True)
    attempt("binding", name, "bool-bound-kw", bound_kw, name, True)
    attempt("binding", name, "direct-kw", direct_kw, 7)
    attempt("binding", name, "root-direct-kw", direct_root_kw, 7)
    attempt("binding", name, "root-wrong-before-kw", direct_root_kw, 1.5)

events = []
class Pretender:
    def __int__(self):
        events.append("int")
        return 7
    def __index__(self):
        events.append("index")
        return 7

fake = Pretender()
for name in ("bit_length", "bit_count"):
    attempt("binding", name, "wrong-user", root_wrong, name, fake)
    attempt("binding", name, "float-own", float_own, name)
    attempt("binding", name, "float-instance", float_instance, name)
assert events == []
print("control", "user-callbacks", events)
print("control", "float-members-absent", hasattr(float, "bit_length"), hasattr(float, "bit_count"))
print("control", "numeric", (-13).real, int.conjugate(-13), bool.numerator.__get__(True, bool),
      (1.25).as_integer_ratio(), format(-13, "d"), format(1.25, ".2f"))
