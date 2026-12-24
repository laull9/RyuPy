import builtins
import subject as origin
from subject import stable as saved

def replacement(value):
    return "real getter setter replacement"

def noop(receiver, key, value):
    print("actual replacement setter", key)

canonical = getattr(builtins, "setattr")
apply = canonical
apply = noop
apply(origin, "stable", replacement)
print("unchanged", origin.direct(5), origin.stable is saved)
apply = canonical
apply(origin, "stable", replacement)
print("actual", origin.direct(5), origin.stable is replacement, saved(5))
apply(origin, "stable", saved)
print("restore", origin.direct(5), origin.direct_untouched(5))
