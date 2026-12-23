events = []
class Base:
    def __setattr__(self, key, value):
        events.append(("base", key, value))
        if key == "locked":
            raise ValueError("locked")
        if key == "ignored":
            return 100
        object.__setattr__(self, key, value + 1)
class Child(Base):
    @property
    def score(self):
        return self._value
    @score.setter
    def score(self, v):
        events.append(("property", v))
        object.__setattr__(self, "_value", v * 2)
def write(obj, n):
    obj.x = n
    print(obj.x)
def change(self, key, value):
    events.append(("changed", key, value))
    object.__setattr__(self, key, value + 10)
obj = Child()
for i in range(4):
    write(obj, i)
setattr(obj, "score", 4)
print(obj.score)
object.__setattr__(obj, "__setattr__", "instance")
write(obj, 8)
obj.ignored = 5
print(hasattr(obj, "ignored"))
try:
    setattr(obj, "locked", 1)
except ValueError as e:
    print(type(e).__name__, str(e))
print(hasattr(obj, "locked"))
object.__setattr__(obj, "x", 9)
print(obj.x)
Base.__setattr__ = change
write(obj, 3)
del Base.__setattr__
write(obj, 4)
write(obj, 5)
Base.__setattr__ = change
write(obj, 6)
print(events)
Base.__setattr__ = object.__setattr__
write(obj, 7)
print(events)

Base.__setattr__ = None
try:
    write(obj, 9)
except TypeError as exc:
    print(type(exc).__name__, str(exc), obj.x)

class Hooks:
    @staticmethod
    def __setattr__(key, value):
        print("static", key, value)
class Typed:
    @classmethod
    def __setattr__(cls, key, value):
        print("class", cls.__name__, key, value)
class Leaf(Typed):
    pass
class StaticLeaf(Hooks):
    pass
StaticLeaf().item = 8
setattr(Leaf(), "item", 9)
