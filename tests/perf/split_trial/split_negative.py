# 精确单码元的容量调整，只改变私有 list 的初始容量。
class Alternative(str):
    def split(self, sep=None, maxsplit=-1):
        print("override", len(self), sep, maxsplit)
        return ["override", self]


class Limit:
    def __index__(self):
        print("index callback")
        return 2


class FailedLimit:
    def __index__(self):
        raise ValueError("before separator")


def check(text, sep, expected):
    result = text.split(sep)
    saved = text.split
    assert result == expected
    assert result == saved(sep) and result == str.split(text, sep)
    assert result == text.split(sep, -1) and result == text.split(maxsplit=-2, sep=sep)
    alias = result
    assert result[0] is alias[0]
    old = result[:]
    alias.append(None)
    result[0] = 41
    assert old == expected and alias[-1] is None and alias[0] == 41
    print("fields", len(text), len(expected))


check("", ",", [""])
check("abc", ",", ["abc"])
check(",x,,y,", ",", ["", "x", "", "y", ""])
check("甲丙乙丙", "丙", ["甲", "乙", ""])
check("a🐚b🐚", "🐚", ["a", "b", ""])
check("a::b::::", "::", ["a", "b", "", ""])
check("a\ud800,\udc00b", ",", ["a\ud800", "\udc00b"])
check("a\ud800\udc00,z", ",", ["a\ud800\udc00", "z"])
check("a\ud800b", "\ud800", ["a", "b"])
check("a\x00b\x00", "\x00", ["a", "b", ""])
for n in [255, 256, 257, 4096]:
    check("," * n, ",", [""] * (n + 1))
for n in [0, 1, 3, 4]:
    left = "x" * 100
    right = "x" * (99900 - n)
    sample = left + "," * n + right
    expected = [sample] if n == 0 else [left] + [""] * (n - 1) + [right]
    check(sample, ",", expected)
token = "abcd-" + str(11011)
assert token.split(",")[0] is token
t = Alternative("hello,world")
assert t.split(",") == ["override", t]
assert str.split(t, ",") == ["hello", "world"]
assert "a,b,c,d".split(",", Limit()) == ["a", "b", "c,d"]
assert "x,y".split(",", 0) == ["x,y"]
assert " a  b ".split() == ["a", "b"]
try:
    "x".split("", FailedLimit())
except ValueError as error:
    print("index error", str(error))
try:
    "x".split("")
except ValueError as error:
    print("empty error", str(error))
try:
    "x".split(1)
except TypeError:
    print("bad type")
print("ok")
