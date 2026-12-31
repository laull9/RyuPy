"""Separate mutation controls for sys.float_info; no source or runtime changes."""
import sys

def show(label, operation):
    try:
        print("ok", label, repr(operation()))
    except Exception as exc:
        print("error", label, type(exc).__name__, str(exc))

# Explicit operations that must not silently change the system facts.
def set_field():
    value = sys.float_info
    value.max = 2.0
    return value.max

def del_field():
    value = sys.float_info
    del value.epsilon
    return "deleted"

def set_unknown():
    value = sys.float_info
    value.extra = 1
    return value.extra

def set_item():
    value = sys.float_info
    value[0] = 2.0
    return value[0]

def del_item():
    value = sys.float_info
    del value[0]
    return "deleted"

def set_type():
    kind = type(sys.float_info)
    kind.extra = 1
    return kind.extra

show("set-field", set_field)
show("del-field", del_field)
show("set-unknown", set_unknown)
show("set-item", set_item)
show("del-item", del_item)
show("set-type", set_type)
show("unchanged", lambda: (sys.float_info.max, sys.float_info.epsilon,
                              len(sys.float_info)))
print("finished mutations")
