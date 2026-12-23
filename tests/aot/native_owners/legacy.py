# 关臂必须维持历史缺失；开臂不以吞掉异常代替结果。
from datetime import date, datetime
t = datetime(2020, 1, 2, 3, 4)
print(t.isoformat())
try:
    print(date.isoformat(t))
except AttributeError:
    print("missing class method")
