# 普适 ascii 内建：真实repr一次，ASCII原对象保身份，非ASCII按码点转义。
from builtins import ascii as canonical

events = []

class Text(str):
    pass

class Holder:
    def __init__(self, value):
        self.value = value
    def __repr__(self):
        events.append("repr")
        return self.value

class Sentinel(Exception):
    pass

class Broken:
    def __init__(self, error):
        self.error = error
    def __repr__(self):
        events.append("bad")
        raise self.error

assert ascii is canonical
for value in ("hello", "é", "字", "😀", "\ud800\udc00", "a\n\x01\U00010000", ["É", "\U0010ffff"]):
    print(ascii(value))
exact = Text("ascii\n\x01")
result = canonical(Holder(exact))
assert result is exact and type(result) is Text
print(ascii(result), events)
wide = Text("é字😀\ud800\udc00")
result = ascii(Holder(wide))
assert type(result) is str and result == "\\xe9\\u5b57\\U0001f600\\ud800\\udc00"
print(result, events)
sentinel = Sentinel("user repr")
try:
    ascii(Broken(sentinel))
except Sentinel as found:
    assert found is sentinel
    print("same repr error", found is sentinel, events)
else:
    raise AssertionError("repr error suppressed")
for callback in (lambda: ascii(), lambda: ascii(1, 2), lambda: ascii(value=1), lambda: ascii(Holder(1))):
    try:
        callback()
    except TypeError as error:
        print(type(error).__name__, str(error))
    else:
        raise AssertionError("missing TypeError")
def parameter(ascii):
    return ascii(3)
print(parameter(lambda value: value+1))
ascii = lambda value: "shadow:" + str(value)
print(ascii(7))
del ascii
assert ascii is canonical
print(ascii("é"), events)
