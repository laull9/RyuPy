def _choice():
    print("choose")
    return True


if _choice():
    count = 4
    payload = [7]
else:
    count = 9
    payload = [8]

_private = 2
_scratch = None
del _scratch


def report():
    global _private
    _private += 1
    return _private, payload[0]


class Item:
    pass
