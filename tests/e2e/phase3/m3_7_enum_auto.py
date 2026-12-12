# 认证的普通 Enum.auto：整数前缀、别名和自定义成员方法逐项对照。
import enum as colors
from enum import auto as next_value, Enum as Kind

class Source(colors.Enum):
    FIRST = colors.auto()
    """成员后的文档字符串不应改变顺序。"""
    SECOND = colors.auto()
    THIRD = colors.auto()
    FOURTH = colors.auto()
    FIFTH = colors.auto()

import warnings
records = warnings.catch_warnings(record=True)
captured = records.__enter__()
warnings.simplefilter("always")

class Choice(Kind):
    HIGH = 6
    LOW = -1
    def label(self):
        return self.name
    NEW = next_value()
    SAME = NEW
    MORE = next_value()

records.__exit__(None, None, None)
print(len(captured), captured[0].category is DeprecationWarning, captured[0].lineno)

class Negative(Kind):
    VALUE = -4
    NEXT = next_value()

class Counter(Kind):
    HIGH = 9223372036854775807
    NEXT = next_value()
    MORE = next_value()

class Sentinel(colors.Enum):
    ABSENT = colors.auto()
    def __repr__(self):
        return 'empty'
    def __bool__(self):
        return False

print([x.value for x in Source], list(Source.__members__))
print([x.value for x in Choice], Choice.SAME is Choice.NEW, Choice(7).label())
print(Negative.NEXT.value, Counter.NEXT.value, Counter.MORE.value)
print(repr(Sentinel.ABSENT), str(Sentinel.ABSENT), bool(Sentinel.ABSENT), [Sentinel.ABSENT])
print(repr(Source.FIRST), str(Source.FIRST), bool(Source.FIRST))
