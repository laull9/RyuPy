# 已有 mappingproxy 对实际字典的活视图；普通类重绑不应改变日期定义者。
from types import MappingProxyType
from datetime import date, datetime
source = {"v": 1}
proxy = MappingProxyType(source)
print(proxy["v"])
source["v"] = 2
print(proxy["v"])
class Local:
    def show(self):
        return 7
class Child(Local):
    pass
c = Child()
held = c.show
def other(self):
    return 9
Local.show = other
print(held(), c.show())
print(datetime.fromordinal(1).isoformat(), date.fromordinal(1).isoformat())
