# 精确字典、活视图及独立游标：只有返回过 StopIteration 才能跳过后续结构检测。
def step(it):
    try:
        print("next", next(it))
    except StopIteration:
        print("end")
    except RuntimeError as error:
        print("error", str(error))


def check(d, source):
    empty = iter(source)
    step(empty)
    d["a"] = 1
    d["b"] = 2
    step(empty)
    exhausted = iter(source)
    last = iter(source)
    step(exhausted)
    step(last)
    d["b"] = 7
    step(exhausted)
    step(last)
    step(exhausted)
    del d["b"]
    step(exhausted)
    step(last)
    d["c"] = 3
    step(exhausted)
    step(last)
    fresh = iter(source)
    step(fresh)
    step(fresh)
    step(fresh)
    d.clear()
    step(fresh)


d = {}
check(d, d)
check(d, d.keys())
check(d, d.values())
check(d, d.items())


# 派生类的 __iter__ 和用户迭代器必须保留原协议，不把字典的终态推广过去。
class UserCursor:
    def __init__(self):
        self.count = 0

    def __iter__(self):
        return self

    def __next__(self):
        self.count += 1
        if self.count == 1:
            return "custom"
        raise StopIteration


class Custom(dict):
    def __iter__(self):
        print("override")
        return UserCursor()


other = Custom()
user = iter(other)
step(user)
other["added"] = 1
step(user)
step(user)
step(iter(other))
