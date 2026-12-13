# 先耗尽、异常恢复、跨段克隆和内部复制；已发布缓存可重入读取。
import itertools
from itertools import tee

calls = []

class Occasional:
    def __iter__(self):
        return self
    def __next__(self):
        step = len(calls)
        calls.append(step)
        if step == 0 or step == 1 or step == 3:
            raise StopIteration(99)
        if step == 4:
            raise KeyError('transient')
        return step

a, b = tee(Occasional())
print(next(a, 'stop'), next(a, 'stop'), calls)
c, = tee(a, 1)
print(next(c), next(a), next(b), calls)
print(next(c, 'stop'), calls)
try:
    next(a)
except KeyError as error:
    print(str(error))
print(next(b), next(c), next(a), calls)

class Loop:
    def __init__(self):
        self.count = 0
    def __iter__(self):
        return self
    def __next__(self):
        self.count += 1
        if self.count == 2:
            print('published', next(slow))
            return next(fast)
        return self.count

fast, slow = tee(Loop())
print(next(fast))
try:
    next(fast)
except RuntimeError as error:
    print(str(error))
print(next(fast), next(slow))

class NotTwice:
    def __init__(self):
        self.count = 0
    def __iter__(self):
        self.count += 1
        if self.count > 1:
            raise ValueError('second iteration')
        return self
    def __next__(self):
        return 1

try:
    tee(NotTwice(), 1)
except ValueError as error:
    print(str(error))

x, = tee(range(59), 1)
for i in range(57):
    next(x)
y = x.__copy__()
z = itertools._tee(x)
print(x is y, y is z, list(z), list(y), list(x))
tail, = tee(z, 1)
print(next(tail, None), list(tail), next(x, None), list(x))

# 名称相同的普通类既不能触发扁平，也不能被当成真实 _tee。
native_type = itertools._tee

class _tee:
    def __init__(self):
        self.n = 0
    def __iter__(self):
        return self
    def __next__(self):
        self.n += 1
        if self.n >= 3:
            raise StopIteration
        return self.n
    def __copy__(self):
        raise AssertionError('shadow copy')

shadow = _tee()
first, second = tee(shadow)
print(isinstance(shadow, native_type), type(first) is native_type)
print(list(first), list(second), shadow.n)
