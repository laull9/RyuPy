# CP 支持类反射，候选范围未实现；显式拒绝不能当成 CP 兼容。
from datetime import date, datetime

for cls in (date, datetime):
    try:
        table = cls.__dict__
        print(cls.__name__, "fromordinal" in table)
    except NotImplementedError:
        print(cls.__name__, "no class table")
