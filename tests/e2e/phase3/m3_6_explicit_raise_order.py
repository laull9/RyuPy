# 显式异常两边先求值，再按顺序实例化；失败不得提前污染目标的历史。
events = []
marker = LookupError("stop")


class Target(ValueError):
    def __init__(self):
        events.append("target")


class Cause(KeyError):
    def __init__(self):
        events.append("cause")


class Invalid:
    def __init__(self):
        events.append("wrong")


def evaluate(key, value):
    events.append(key)
    if value is marker:
        raise marker
    return value


def deliver(value, reason):
    raise evaluate("left", value) from evaluate("right", reason)


active = RuntimeError("active")
try:
    raise active
except RuntimeError:
    try:
        deliver(Target, Cause)
    except Target as caught:
        print(events, type(caught.__cause__) is Cause)
        print(caught.__context__ is active, caught.__suppress_context__)
        frame = caught.__traceback__.tb_next
        print(frame.tb_frame.f_code.co_name, frame.tb_lineno, frame.tb_next is None)
    events.clear()
    try:
        deliver(Target, marker)
    except LookupError as error:
        print(events, error is marker, error.__context__ is active)
    saved = ValueError("untouched")
    events.clear()
    try:
        deliver(saved, Invalid)
    except TypeError as failure:
        print(events, str(failure), failure.__context__ is active)
        print(saved.__context__ is None, saved.__traceback__ is None, saved.__suppress_context__)
