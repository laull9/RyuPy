"""Independent CPython oracle for the immutable sys.float_info struct-sequence."""
import sys

def show(label, operation):
    try:
        value = operation()
        print("ok", label, repr(value))
    except Exception as exc:
        print("error", label, type(exc).__name__, str(exc))

def field(value):
    return (type(value).__name__, value)

show("max", lambda: field(sys.float_info.max))
show("max_exp", lambda: field(sys.float_info.max_exp))
show("max_10_exp", lambda: field(sys.float_info.max_10_exp))
show("min", lambda: field(sys.float_info.min))
show("min_exp", lambda: field(sys.float_info.min_exp))
show("min_10_exp", lambda: field(sys.float_info.min_10_exp))
show("dig", lambda: field(sys.float_info.dig))
show("mant_dig", lambda: field(sys.float_info.mant_dig))
show("epsilon", lambda: field(sys.float_info.epsilon))
show("radix", lambda: field(sys.float_info.radix))
show("rounds", lambda: field(sys.float_info.rounds))
show("read-identity", lambda: sys.float_info is sys.float_info)

def named():
    from sys import float_info
    return float_info is sys.float_info
show("named-identity", named)

show("len", lambda: len(sys.float_info))
show("tuple", lambda: tuple(sys.float_info))
show("index-first", lambda: field(sys.float_info[0]))
show("index-last", lambda: field(sys.float_info[-1]))
show("index-middle", lambda: field(sys.float_info[7]))
show("slice", lambda: (type(sys.float_info[1:8:2]).__name__, sys.float_info[1:8:2]))
show("slice-reverse", lambda: sys.float_info[::-1])
show("iter", lambda: tuple(iter(sys.float_info)))
show("contains", lambda: (sys.float_info.max in sys.float_info, 999 in sys.float_info))
show("index-method", lambda: sys.float_info.index(sys.float_info.epsilon))
show("count-method", lambda: sys.float_info.count(sys.float_info.mant_dig))

def unpack():
    a, b, c, d, e, f, g, h, i, j, k = sys.float_info
    return (a, b, c, d, e, f, g, h, i, j, k)
show("unpack", unpack)

show("type-repr", lambda: repr(type(sys.float_info)))
show("type-name", lambda: type(sys.float_info).__name__)
show("type-qualname", lambda: type(sys.float_info).__qualname__)
show("type-module", lambda: type(sys.float_info).__module__)
show("type-identity", lambda: (type(sys.float_info) is sys.float_info.__class__,
                                   type(type(sys.float_info)) is type))
show("base", lambda: type(sys.float_info).__base__ is tuple)
show("bases", lambda: type(sys.float_info).__bases__)
show("mro", lambda: type(sys.float_info).__mro__)
show("isinstance", lambda: (isinstance(sys.float_info, tuple),
                               isinstance(sys.float_info, type(sys.float_info)),
                               isinstance(sys.float_info, object)))
show("issubclass", lambda: (issubclass(type(sys.float_info), tuple),
                               issubclass(type(sys.float_info), object)))
show("instance-metadata", lambda: (sys.float_info.n_fields,
                                      sys.float_info.n_sequence_fields,
                                      sys.float_info.n_unnamed_fields))
show("type-metadata", lambda: (type(sys.float_info).n_fields,
                                  type(sys.float_info).n_sequence_fields,
                                  type(sys.float_info).n_unnamed_fields))
show("repr", lambda: repr(sys.float_info))
show("str", lambda: str(sys.float_info))
show("hash", lambda: hash(sys.float_info))
show("hash-equal-tuple", lambda: hash(sys.float_info) == hash(tuple(sys.float_info)))
show("eq-tuple", lambda: sys.float_info == tuple(sys.float_info))
show("eq-tuple-reverse", lambda: tuple(sys.float_info) == sys.float_info)
show("ne-list", lambda: sys.float_info != list(sys.float_info))
show("order-shorter", lambda: sys.float_info > tuple(sys.float_info)[:-1])
show("getattr", lambda: getattr(sys.float_info, "epsilon"))
show("getattr-missing-default", lambda: getattr(sys.float_info, "not_a_field", "sentinel"))
show("hasattr-missing", lambda: hasattr(sys.float_info, "not_a_field"))
show("missing-attribute", lambda: getattr(sys.float_info, "not_a_field"))
show("missing-type-attribute", lambda: getattr(type(sys.float_info), "not_a_field"))
show("index-out-of-range", lambda: sys.float_info[11])
show("negative-out-of-range", lambda: sys.float_info[-12])
show("index-wrong-type", lambda: sys.float_info["max"])
show("order-wrong-type", lambda: sys.float_info < list(sys.float_info))

show("type-field-descriptor", lambda: repr(type(sys.float_info).max))
show("type-field-binding", lambda: type(sys.float_info).max.__get__(sys.float_info, type(sys.float_info)))
show("construct-type", lambda: type(sys.float_info)(tuple(sys.float_info)))
print("finished float-info")
