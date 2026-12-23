# 保留两边表达式与构造的次序：准备目标不得早于原因表达式及校验。
events = []
sentinel = LookupError("marker")


class Target(ValueError):
    def __init__(self):
        events.append("target")


class Cause(KeyError):
    def __init__(self):
        events.append("cause")


class Broken(Exception):
    def __init__(self):
        events.append("broken")
        raise sentinel


class Impostor:
    def __init__(self):
        events.append("wrong")


def evaluate(label, value):
    events.append(label)
    if value is sentinel:
        raise sentinel
    return value


def attempt(left, right):
    events.clear()
    try:
        raise evaluate("left", left) from evaluate("right", right)
    except BaseException as exc:
        print(events, exc.__context__ is outer, exc.__suppress_context__)
        if exc is sentinel:
            print("marker")
        elif isinstance(exc, TypeError):
            print(str(exc))
        else:
            print(isinstance(exc, Target), isinstance(exc.__cause__, Cause), exc.__cause__ is right)


outer = RuntimeError("active")
try:
    raise outer
except RuntimeError:
    attempt(Target, Cause)
    attempt(Target, Cause())
    attempt(Target, None)
    attempt(Impostor, Cause)
    attempt(sentinel, Cause)
    attempt(Target, sentinel)
    attempt(Broken, Cause)
    attempt(Target, Broken)
    original = Target()
    attempt(original, Impostor)
    print(original.__context__ is None, original.__cause__ is None, original.__suppress_context__)

# 原因表达式改变同一变量，抛出的必须是左侧已读取的对象。
def rebind():
    global current
    current = ValueError("after")
    return None


current = ValueError("before")
saved = current
try:
    raise current from rebind()
except ValueError as raised:
    print(raised is saved, raised is current, raised.__suppress_context__)
