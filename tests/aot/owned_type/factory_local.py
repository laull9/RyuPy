"""Raw own namespace before type.__new__, no accidental early publication."""
events = []
held = []


class Audit(type):
    def __init__(cls, name, bases, ns):
        events.append(("meta", ns["alias"] is ns["shared"]))
        held.append(ns)
        ns["alias"] = 91
        cls.seen = 12


class First(metaclass=Audit):
    __slots__ = ()
    shared = []
    alias = shared
    events.append(("own", alias is shared))


assert First.alias is First.shared
assert held[0]["alias"] == 91 and "seen" not in held[0]
assert First.seen == 12 and "__doc__" not in held[0]
assert events == [("own", True), ("meta", True)]
print(events, First.seen, held[0]["alias"])
