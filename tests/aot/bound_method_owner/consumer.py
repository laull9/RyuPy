"""未改 SortedContainers 公共 key 持有用户回调；容器注册后还能识别原接收者。"""
from sortedcontainers import SortedKeyList
class Metric:
    def __init__(self, sign): self.sign=sign
    def key(self, n): return self.sign*n
ascending=Metric(1)
descending=Metric(-1)
first=SortedKeyList([3,1,2],key=ascending.key)
second=SortedKeyList([3,1,2],key=descending.key)
first.add(4)
second.add(4)
print(list(first),list(second))
a=first.key
b=second.key
print(a.__func__ is b.__func__,a.__self__ is ascending,b.__self__ is descending,a(7),b(7))
