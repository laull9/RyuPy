__state__ = 8
__discard__ = None
del __discard__


def _choose():
    print("choose state")
    return False


if _choose():
    payload = [1]
    __state__ = 10
else:
    payload = [2]
    __state__ = 11


def advance():
    global __state__
    __state__ += 1
    return __state__
