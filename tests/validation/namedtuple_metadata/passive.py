"""只为 CP 提供依据：抽样协议不会隐式读取两个名字，子类/自定义描述符则确有副作用。"""
import copy
import pickle
from typing import NamedTuple

events = []


class Catalog(NamedTuple):
    number: int

    @property
    def __author__(self):
        events.append(self)
        return self.number

    __version__ = __author__


class Derived(Catalog):
    pass


for name in ('__version__', '__author__'):
    assert all(name not in base.__dict__ for base in (type, object, tuple))
    assert getattr(Derived, name) is Catalog.__dict__[name] is Catalog.__author__
    assert type(getattr(Catalog, name)) is property
    row = Catalog(6)
    assert len(row) == 1 and tuple(row) == (6,) and hash(row) == hash((6,))
    assert repr(row) == str(row) == 'Catalog(number=6)'
    assert row == copy.copy(row) == copy.deepcopy(row) == pickle.loads(pickle.dumps(row, protocol=4))
    assert not events
    derived = Derived(7)
    assert getattr(derived, name) == 7 and len(events) == 1 and events.pop() is derived


class Disguised(property):
    def __get__(self, instance, owner):
        events.append(instance)
        return 42


class Custom(NamedTuple):
    number: int
    __version__ = Disguised(lambda self: -1)


assert not events
item = Custom(1)
assert Custom.__version__ == item.__version__ == 42
assert len(events) == 2 and events[0] is None and events[1] is item
print('passive:2 inherited:2 custom:2')
