# 保存方法固定接收者而非内容；读取后替换变量，仍观察原集合后续修改。
from itertools import islice

s = {1, 3}
alias = s
method = s.__contains__
print(method.__self__ is alias, method.__name__, method.__qualname__)
print(method is s.__contains__, method == s.__contains__, method == {1, 3}.__contains__)
print(method(1), s.__contains__(2))

cursor = filter(method, islice([1, 2, 3, 4], 1, None))
s = {2}
alias.add(4)
print(list(map(list, [cursor])))
print(method(2), s.__contains__(2))
print({frozenset([1])}.__contains__({1}), alias.__contains__({1}))

try:
    method()
except TypeError as exc:
    print(str(exc))
try:
    alias.__contains__(1, 2)
except TypeError as exc:
    print(str(exc))
try:
    method(value=1)
except TypeError as exc:
    print(str(exc))
try:
    set().__contains__([])
except TypeError as exc:
    print(str(exc))

class Bad:
    def __hash__(self):
        print("hash")
        raise ValueError("bad key")

it = filter(method, [2, Bad(), 4])
print("ready")
try:
    next(it)
except ValueError as exc:
    print(str(exc))
print(next(it))
