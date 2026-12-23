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
