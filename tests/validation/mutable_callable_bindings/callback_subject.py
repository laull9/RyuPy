def target(value: int) -> int:
    return value + 1

def invoke(callback):
    return target(callback())

def invoke_keyword(callback):
    return target(value=callback())

def paired(a, b):
    return ("old pair", a, b)

def invoke_pair(first, second):
    return paired(first(), second())

def stable(value: int) -> int:
    return value * 2

def inside_stable(value: int) -> int:
    return stable(value)

def defaulted(x, extra=2):
    return (x, extra)

def omitted(x):
    return defaulted(x)

def pause_target(x):
    return x

def paused():
    yield pause_target((yield "need"))
