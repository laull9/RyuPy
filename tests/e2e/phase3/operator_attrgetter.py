# operator.attrgetter：重复读取不能缓存属性值，各路径必须从本次原对象开始。
import operator
from operator import attrgetter

events = []

class Part:
    def __init__(self, number):
        self.number = number

    def read(self):
        return self.number

    def __getattr__(self, name):
        events.append(name)
        return self

class Device:
    def __init__(self):
        self.count = 0

    @property
    def part(self):
        self.count += 1
        events.append(self.count)
        return Part(self.count)

    @property
    def broken(self):
        events.append("broken")
        raise failure

class Holder:
    read = attrgetter("part.read")

failure = ValueError("boom")
device = Device()
get = attrgetter("part.number", "part.number", "count")
print(operator.attrgetter is attrgetter, type(get) is attrgetter, isinstance(get, attrgetter))
print(get.__class__ is attrgetter, attrgetter.__module__, attrgetter.__name__, callable(get))
print(repr(get), get(device), events)
print(Holder().read(device)())
print(attrgetter("part..x.")(device).number, events)
print(get.__call__.__self__ is get, get.__call__(device))
print(attrgetter.__call__(get, device))
try:
    attrgetter("part.number", "broken", "part.number")(device)
except ValueError as error:
    print(error is failure, events)

class Simple:
    pass

sample = Simple()
sample.value = []
value = attrgetter("value")
print(value(sample) is sample.value)
sample.value = 3
print(value(sample))
try:
    attrgetter("missing")(sample)
except AttributeError as exc:
    print(str(exc))
for args in [(), (1,), ("field", None)]:
    try:
        attrgetter(*args)
    except TypeError as exc:
        print(str(exc))
for args in [(), (1, 2)]:
    try:
        get(*args)
    except TypeError as exc:
        print(str(exc))
try:
    attrgetter(1, key="x")
except TypeError as exc:
    print(str(exc))
try:
    get(device, key="x")
except TypeError as exc:
    print(str(exc))
try:
    attrgetter.__call__(42, device)
except TypeError as exc:
    print(str(exc))

# 显式验证普通用户描述符、字段遮蔽、属性抛出后的兜底不重复执行。
class Label:
    def __get__(self, instance, owner):
        print("label", instance is None, owner.__name__)
        return 13

class Force:
    def __get__(self, instance, owner):
        print("force", owner.__name__)
        return 17
    def __set__(self, instance, value):
        raise AssertionError("unexpected write")

class Parent:
    label = Label()
    @property
    def hidden(self):
        print("probe")
        raise AttributeError("fallback")

class Child(Parent):
    def __getattr__(self, name):
        print("on_missing", name)
        if name == "hidden":
            return 21
        raise AttributeError("stopped")

child = Child()
read = attrgetter("label")
print(read(Child), read(child), attrgetter("hidden")(child))
child.label = 19
print(read(child))
Parent.label = Force()
print(read(child))
try:
    attrgetter("nope")(child)
except AttributeError as exc:
    print(str(exc))
print(attrgetter("__func__")(Part(7).read) is Part.read)
print(attrgetter("__module__", "__qualname__")(Part.read))
