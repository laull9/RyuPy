# 跨模块使用定义时读取的真实基类；原生构造不得复制根的类身份。
import records
from dataclasses import fields, is_dataclass

class Reading(records.Measurement):
    unit: str = "ms"

    def scaled(self, factor):
        return self.ticks * factor

item = Reading("hall", ticks=7)
print(Reading.__base__ is records.Measurement, type(item) is Reading, isinstance(item, records.Measurement))
print(item, item.scaled(10), is_dataclass(item), fields(Reading)[0] is fields(records.Measurement)[0])
print(Reading.__dataclass_fields__ is records.Measurement.__dataclass_fields__)
print(Reading("hall", 7) == item, item == records.Measurement("hall", 7))

# 两个不同的可变值和顺序副作用；显式传值（包括 None）不得触发工厂。
class Plan(records.Settings):
    pass

a = Plan()
b = Plan()
a.tags["key"] = 7
a.samples.append(8)
print(a.tags, b.tags, a.samples, b.samples, records.events)
print(a.tags is b.tags, a.samples is b.samples, type(b) is Plan)
records.events.clear()
explicit = {"shared": 1}
c = Plan(explicit, samples=None)
print(c.tags is explicit, c.samples is None, records.events)
d = Plan(samples=[])
print(d.tags, d.samples, records.events)
records.events.clear()
records.should_fail = True
try:
    Plan()
except ValueError as e:
    print(type(e).__name__, str(e), records.events)
records.should_fail = False
records.events.clear()
print(Plan().tags, records.events)
records.events.clear()

class Manual(records.Settings):
    def __init__(self, value):
        self.tags = value
        self.samples = None

print(Manual(explicit).tags is explicit, records.events)
