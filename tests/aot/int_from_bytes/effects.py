events = []


def attempt(source, order, flag):
    events.clear()
    try:
        print(int.from_bytes(source, order, signed=flag), events)
    except (ValueError, TypeError, OverflowError) as error:
        print(type(error).__name__, str(error), events)


class Sign:
    def __bool__(self):
        events.append("bool")
        buffer.append(3)
        return True


class Hook:
    def __iter__(self):
        raise ValueError("must not iterate")

    def __bytes__(self):
        events.append("bytes")
        return b"\x80\x02"


class Wrong:
    def __bytes__(self):
        return bytearray(b"a")


class Element:
    def __index__(self):
        events.append("index")
        return 4


class ElementError:
    def __index__(self):
        raise OverflowError("from callback")


class Source:
    def __iter__(self):
        events.append("source.iter")
        return iter([Element(), 2])

    def __len__(self):
        events.append("source.len")
        raise TypeError("no len")

    def __length_hint__(self):
        events.append("source.hint")
        return 2


class Sequence:
    def __getitem__(self, n):
        events.append(n)
        if n == 2:
            raise IndexError("done")
        return n + 1


class BrokenIter:
    def __iter__(self):
        events.append("iter")
        raise TypeError("non-iterable")


def broken():
    events.append("first")
    yield 5
    events.append("invalid")
    yield 300
    events.append("retained")
    yield 9


buffer = bytearray(b"\xff\x01")
attempt(buffer, "big", Sign())
attempt(Hook(), "big", Sign())
attempt(Hook(), None, Sign())
attempt(Hook(), "invalid", Sign())
attempt(Wrong(), "big", False)
attempt(Source(), "little", Sign())
attempt(Sequence(), "big", False)
attempt([ElementError()], "big", False)
attempt(BrokenIter(), "big", False)
stream = broken()
attempt(stream, "big", False)
print(next(stream), events)


class IndexTypeError:
    def __index__(self):
        events.append("index.error")
        raise TypeError("bad index callback")


class BadLength:
    def __iter__(self):
        events.append("len.iter")
        return iter([6, 7])

    def __len__(self):
        events.append("len.error")
        raise TypeError("no size")


class BadNext:
    def __iter__(self):
        return self

    def __next__(self):
        events.append("next.error")
        raise TypeError("bad next callback")


attempt([IndexTypeError()], "little", False)
attempt(BadLength(), "big", False)
attempt(BadNext(), "little", False)
