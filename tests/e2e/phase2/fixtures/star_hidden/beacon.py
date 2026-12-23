class __resource__:
    def read(self):
        return 7


def _choose():
    print("choose hidden")
    return True


if _choose():
    value = 1
    obj = __resource__()
else:
    value = 2
    obj = __resource__()


def factory():
    return __resource__
