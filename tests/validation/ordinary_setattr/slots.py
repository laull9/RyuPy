events = []
class Holder:
    __slots__ = ()
    def __setattr__(self, key, value):
        events.append((key, value))
        if key != "sink":
            object.__setattr__(self, key, value)
x = Holder()
x.sink = 7
try:
    x.invalid = 8
except AttributeError as e:
    print(type(e).__name__, str(e))
print(events)
