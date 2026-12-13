"""对齐原生包装和 CPython 的共同可见值；不假装内建方法有可写默认值。"""
import re
from collections import deque

p, q = re.compile("a"), deque(maxlen=2)
f, g = p.match, q.append
other, q2 = re.compile("b"), deque(maxlen=1)
print(f is p.match, g is q.append)
print(bool(f("a")), bool(other.match("a")))
print(bool(p.match("xa", 1)), bool(p.match("xa", 1, 1)))
print(bool(p.match(*("xa", 1))), bool(p.match("xa", pos=1)))
g("kept")
q2.append("other")
q.appendleft("left")
print(q.popleft(), q.pop(), q2.pop())
for fn in (lambda: p.match(), lambda: q.append(value=1), lambda: q.append("x", "y"), lambda: q.append()):
    try:
        fn()
    except TypeError:
        print("TypeError")
    else:
        raise AssertionError("未拒绝")
assert not q
