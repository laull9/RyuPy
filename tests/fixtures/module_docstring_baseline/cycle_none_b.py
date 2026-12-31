"cycle-second"
import cycle_none_a
try:
    from cycle_none_a import __doc__ as observed
    print("partial-none-from", observed is None, observed is cycle_none_a.__doc__)
except ImportError as exc:
    print("partial-none-from-error", type(exc).__name__, str(exc))
try:
    print("partial-none-attr", cycle_none_a.__doc__ is None)
except AttributeError as exc:
    print("partial-none-attr-error", type(exc).__name__, str(exc))
b_mark = "b-ready"
