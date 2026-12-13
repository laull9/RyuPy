"""Real NetworkX 3.3 configuration; later classes exercise unrelated protocol and retry."""
from dataclasses import dataclass
from networkx.utils.configs import Config, NetworkXConfig, config
from collections.abc import Mapping

print("type", type(config) is NetworkXConfig, isinstance(config, NetworkXConfig),
      isinstance(config, Config), type(config)._orig_class is NetworkXConfig,
      isinstance(config, Mapping))
print("init", config.backend_priority, len(config.backends), config.cache_converted_graphs, repr(config))
for key, value in [("backend_priority", False), ("backends", {}), ("cache_converted_graphs", 1)]:
    try:
        config[key] = value
    except TypeError:
        print("bad-type", key)
config.cache_converted_graphs = True
print("ok", config["cache_converted_graphs"])
dyn = Config(eggs=3, milk="yes")
print("dynamic", dyn.eggs, dyn.milk, type(dyn) is Config, type(dyn)._orig_class is Config,
      type(dyn).__slots__, repr(dyn))
try:
    dyn.new = 9
except AttributeError:
    print("closed")
try:
    del dyn.eggs
except TypeError:
    print("delete", dyn.eggs)

events = []


@dataclass(slots=True, eq=False, kw_only=True, match_args=False, init=False)
class Message:
    def __init_subclass__(cls, closed=True):
        events.append(("child", cls.__name__, closed))
        cls.closed = closed

    def __new__(kind, **kwargs):
        cls = dataclass(kw_only=True, match_args=False, eq=False, repr=kind.closed, slots=kind.closed)(kind)
        obj = object.__new__(cls)
        obj.__init__(**kwargs)
        return obj

    def __setattr__(self, key, value):
        events.append(("set", key, value))
        object.__setattr__(self, key, value)

    def __delattr__(self, key):
        events.append(("delete", key))
        object.__delattr__(self, key)


class Request(Message):
    a: int
    b: str


class Reply(Message, closed=False):
    tag: str


x = Request(a=2, b="c")
y = Request(a=4, b="d")
z = Reply(tag="ok")
z.extra = 3
del z.extra
print("result", x.a, y.b, z.tag, type(x) is type(y), isinstance(x, Request), isinstance(z, Reply),
      z.__dict__, events)

events = []


@dataclass(slots=True, eq=False, kw_only=True, match_args=False, init=False)
class Plain:
    def __init_subclass__(cls, key=True):
        events.append(("hook", key))
        if len(events) == 2:
            raise ValueError("failed replacing")

    def __new__(cls, **kwargs):
        current = dataclass(slots=True, eq=False, kw_only=True, match_args=False)(cls)
        item = object.__new__(current)
        item.__init__(**kwargs)
        return item

    def __setattr__(self, key, value):
        events.append(("set", key, value))
        object.__setattr__(self, key, value)


class Packet(Plain, key=False):
    seq: int


before = Packet
try:
    lost = Packet(seq=1)
except ValueError:
    print("error", before is Packet, events)
ok = Packet(seq=2)
print("retried", ok.seq, type(ok) is Packet, events)
