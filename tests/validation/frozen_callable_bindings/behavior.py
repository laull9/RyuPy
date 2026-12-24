def quote(x: int) -> int:
    return x * 3

def billing(x: int) -> int:
    return quote(x) + 1

def defaulted(x, extra=2):
    return (x, extra)

def omitted(x):
    return defaulted(x)

def pause_target(x):
    return ("pause", x)

def paused():
    yield pause_target((yield "need"))

def replacement(x):
    return ("new", x)
