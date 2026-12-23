# 构造时只获取迭代器；原项身份、惰性真值及异常后的消费位置。
class Source:
    def __iter__(self):
        print("iter")
        self.n = 0
        return self

    def __next__(self):
        self.n += 1
        print("read", self.n)
        if self.n == 3:
            raise ValueError("source")
        if self.n == 6:
            raise StopIteration(66)
        return self.n

class Result:
    def __init__(self, n):
        self.n = n

    def __bool__(self):
        print("test", self.n)
        if self.n == 4:
            raise ValueError("truth")
        return self.n != 1

def predicate(n):
    print("call", n)
    if n == 5:
        raise ValueError("callback")
    return Result(n)

make = filter
it = make(predicate, Source())
print(iter(it) is it, type(it) is filter, isinstance(it, make), it.__class__ is make)
print(next(it))
for n in range(4):
    try:
        print(next(it))
    except ValueError as exc:
        print(str(exc))
    except StopIteration as exc:
        print("stop", exc.value)
print(it.__next__())
token = [3]
items = [None, False, "", [], token]
pick = filter(None, items)
items.append(8)
print(next(pick) is token, list(pick), next(pick, "done"))
print(list(filter(bool, [0, 1, 2])))
print(list(filter(42, [])))
try:
    next(filter(42, [1]))
except TypeError as exc:
    print(str(exc))

def pause(n):
    if n < 3:
        raise StopIteration(n)
    return True

nested = map(int, filter(None, filter(pause, [1, 2, 3])))
try:
    next(nested)
except StopIteration as exc:
    print(exc.value)
print(next(nested, "default"), next(nested))

def reenter(n):
    if n == 1:
        print("inner", next(cursor))
    return True

cursor = filter(reenter, [1, 2, 3])
print("outer", next(cursor), list(cursor))
