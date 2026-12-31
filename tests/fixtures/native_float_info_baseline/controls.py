"""Existing immutable sys/version and ordinary tuple controls, not new behavior."""
import sys

def show(label, operation):
    try:
        print("ok", label, repr(operation()))
    except Exception as exc:
        print("error", label, type(exc).__name__, str(exc))

def version_named():
    from sys import version_info
    return version_info is sys.version_info

def int_named():
    from sys import int_info
    return int_info is sys.int_info

show("version-identity", version_named)
show("version-fields", lambda: (sys.version_info.major, sys.version_info.minor,
                                   sys.version_info.micro, sys.version_info.releaselevel,
                                   sys.version_info.serial))
show("version-tuple", lambda: tuple(sys.version_info))
show("version-index-slice", lambda: (sys.version_info[-1], sys.version_info[1:3]))
show("version-type", lambda: (type(sys.version_info).__name__,
                                 type(sys.version_info).__module__,
                                 isinstance(sys.version_info, tuple),
                                 issubclass(type(sys.version_info), tuple)))
show("version-base", lambda: type(sys.version_info).__base__ is tuple)
show("version-metadata", lambda: (sys.version_info.n_fields,
                                     sys.version_info.n_sequence_fields,
                                     sys.version_info.n_unnamed_fields))
show("version-repr", lambda: repr(sys.version_info))
show("version-hash-eq", lambda: (hash(sys.version_info) == hash(tuple(sys.version_info)),
                                    sys.version_info == tuple(sys.version_info)))
show("version-missing", lambda: getattr(sys.version_info, "not_a_field"))

def set_version():
    value = sys.version_info
    value.major = 4
    return value.major
show("version-immutable", set_version)

show("int-identity", int_named)
show("int-fields", lambda: (sys.int_info.bits_per_digit, sys.int_info.sizeof_digit,
                               sys.int_info.default_max_str_digits,
                               sys.int_info.str_digits_check_threshold))
show("int-tuple", lambda: tuple(sys.int_info))
show("int-type", lambda: (type(sys.int_info).__name__, type(sys.int_info).__module__,
                             isinstance(sys.int_info, tuple)))
show("ordinary-tuple", lambda: (type((1, 2, 3)).__name__, len((1, 2, 3)),
                                  (1, 2, 3)[-1], (1, 2, 3)[1:], tuple(iter((1, 2, 3)))))
show("ordinary-tuple-hash", lambda: (hash((1, 2, 3)), hash((1, 2, 3)) == hash(tuple([1, 2, 3]))))
show("ordinary-tuple-compare", lambda: ((1, 2, 3) > (1, 2), (1, 2, 3) == tuple([1, 2, 3])))
print("finished controls")
