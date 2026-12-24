# 普通直接Enum的真实排序；成员别名、方法绑定和二元反射顺序。
from enum import Enum as Ordered
from typing import Any
class Level(Ordered):
    FIRST = 5
    SECOND = 12
    ALIAS = FIRST
    LAST = 30
    def __lt__(self, other: Any) -> Any:
        if isinstance(other, Level):
            return self.value < other.value
        return NotImplemented
    def tag(self):
        return self.name.lower()
a,b=Level.FIRST,Level.SECOND
print("identity", Level.ALIAS is a, Level(5) is a, a.__class__ is Level, hash(a)==hash(Level.ALIAS))
print("order", a < b, b > a, a < a, [x.tag() for x in sorted([b,Level.LAST,a])], min([b,a]) is a, max([a,b]) is b)
m=a.__lt__
print("binding", m(b), Level.__lt__(a,b), m(1) is NotImplemented, a.name, a.value)
for which in range(2):
    try:
        if which==0:
            print(a < 1)
        else:
            print(a <= b)
    except TypeError:
        print("missing")
