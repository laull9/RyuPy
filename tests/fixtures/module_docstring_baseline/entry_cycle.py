import cycle_none_a
import cycle_none_b
print("cycle-ready", cycle_none_a.a_mark, cycle_none_b.b_mark)
for label, obj in [("a", cycle_none_a), ("b", cycle_none_b)]:
    try:
        print("cycle-attribute", label, repr(obj.__doc__))
    except AttributeError as exc:
        print("cycle-attribute-error", label, type(exc).__name__, str(exc))
print("finished cycle")
