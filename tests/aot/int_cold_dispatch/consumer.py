"""原版 SortedContainers 公共序列在未改变业务源码下使用实际整数子类；不改包实现。"""
from sortedcontainers import SortedList
class Point(int):pass
source=[Point(2**70+i) for i in range(63,-1,-1)]
ordered=SortedList(source)
print(len(ordered),type(ordered[0]) is Point,ordered[-1] is source[0])
print(ordered.bisect_left(2**70+17),ordered.bisect_right(Point(2**70+17)))
print(ordered.count(Point(2**70+16)))
ordered.remove(2**70+15)
ordered.add(Point(-2**70))
print(len(ordered),ordered[0],ordered[15],ordered[16])
