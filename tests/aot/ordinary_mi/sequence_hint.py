# iter 在前，len/hint 的接收者是输入，不是返回的游标；set 和 max 不请求列表提示。
events = []


class Cursor:
    def __init__(self):
        self.step = 0

    def __iter__(self):
        raise AssertionError("re-iterated cursor")

    def __next__(self):
        self.step += 1
        events.append("n")
        if self.step == 3:
            raise StopIteration
        return 3 - self.step

    def __length_hint__(self):
        raise AssertionError("hint requested from cursor")


class Index:
    def __index__(self):
        events.append("index")
        return 2


class Source:
    def __init__(self, mode):
        self.mode = mode

    def __iter__(self):
        events.append("iter")
        if self.mode == "iter-error":
            raise KeyError("iter")
        return Cursor()

    def __len__(self):
        events.append("len")
        if self.mode == "length":
            return Index()
        if self.mode == "negative-length":
            return -1
        if self.mode == "bad-length":
            raise ValueError("len")
        if self.mode == "bad-result":
            return 1.25
        raise TypeError("unsized")

    def __length_hint__(self):
        events.append("hint")
        if self.mode == "type":
            raise TypeError("no hint")
        if self.mode == "negative":
            return -1
        if self.mode == "index":
            return Index()
        if self.mode == "not-implemented":
            return NotImplemented
        if self.mode == "overflow":
            return 1 << 100
        if self.mode == "bad-hint":
            raise ValueError("hint")
        return 8193


class GetterError:
    def __iter__(self):
        events.append("iter")
        return Cursor()

    @property
    def __length_hint__(self):
        events.append("getter")
        raise TypeError("hint getter")


def test(op, mode, item):
    events.clear()
    try:
        if op == "list":
            output = list(item)
        elif op == "tuple":
            output = tuple(item)
        elif op == "sorted":
            output = sorted(item)
        elif op == "set":
            output = sorted(set(item))
        else:
            output = max(item)
        print(op, mode, events, output)
    except (ValueError, TypeError, OverflowError, KeyError) as exc:
        print(op, mode, events, type(exc).__name__, str(exc))


for op in ("list", "sorted", "tuple"):
    for mode in ("length", "negative-length", "bad-length", "iter-error", "type", "negative",
                 "index", "not-implemented", "overflow", "bad-hint", "bad-result", "long"):
        test(op, mode, Source(mode))
    test(op, "getter", GetterError())


class Plain:
    def __iter__(self):
        events.append("iter")
        return iter([3, 2, 1])

    def __len__(self):
        raise AssertionError("unexpected source hint")


for op in ("set", "max"):
    test(op, "no-hint", Plain())
