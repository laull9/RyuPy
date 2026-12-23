# all/any 借用迭代器：消费至首个决定性元素，保留未读项和显式 close。
events = []


def stream(value):
    try:
        events.append("first")
        yield value
        events.append("second")
        yield 81
        raise AssertionError("over-read")
    finally:
        events.append("closed")


print("empty", any([]), all(()), any(""), all(range(0)))
a = stream(True)
print("any", any(a), events)
print("tail", next(a), events)
a.close()
print("closed", events)
events.clear()
b = stream(False)
print("all", all(b), events)
print("tail", next(b), events)
b.close()
print("closed", events)
events.clear()


class Broken:
    def __bool__(self):
        events.append("truth")
        raise ValueError("truth")


bad = iter([Broken(), 9])
try:
    all(bad)
except ValueError as error:
    print("truth-error", str(error), events, next(bad))


def fails():
    yield False
    raise ValueError("next")


try:
    any(fails())
except ValueError as error:
    print("next-error", str(error))


class Extend:
    def __bool__(self):
        values.append(True)
        return False


values = [Extend()]
print("live", any(values), len(values))
print("scalar", all([False]), any((True,)), all("xy"), any(b"\x00\x01"))
