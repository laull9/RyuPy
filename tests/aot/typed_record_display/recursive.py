"""有限递归产生文本；真正递归只比较可捕获异常类型，不能依赖不同运行时的栈深阈值。"""
from typing import NamedTuple
class Entry(NamedTuple):
    n: int
    def __repr__(self):
        if self.n == 0: return "ok"
        if self.n > 0: return repr(Entry(self.n - 1))
        return repr(self)
try:
    repr(Entry(-1))
except RecursionError:
    print("recursion")
print(repr(Entry(7)), str(Entry(0)))
