# 所有文本方法均按实际接收者调用；只有展开和切分属于异常捕获区。
import inspect

lines = ["  title", "    body", ""]


class Expanded(str):
    def split(self, sep):
        print("split", sep == "\n")
        return lines


class Doc(str):
    def expandtabs(self):
        print("expand")
        return Expanded("ignored")


class Fallback:
    def __getattr__(self, key):
        print("lookup", key)
        return self.expand

    def expand(self):
        return "  first\n  second"


class Unreadable:
    @property
    def expandtabs(self):
        raise UnicodeError("attribute")


class BrokenSplit:
    def expandtabs(self):
        return self

    def split(self, sep):
        raise UnicodeError("split")


class BrokenLine(str):
    def lstrip(self):
        raise UnicodeError("strip")


print(inspect.cleandoc(Doc("ignored")))
print(lines)
print(inspect.cleandoc(Fallback()))
print(inspect.cleandoc(Unreadable()), inspect.cleandoc(BrokenSplit()))
lines.append(BrokenLine("bad"))
try:
    inspect.cleandoc(Doc("ignored"))
except UnicodeError as err:
    print("propagated", str(err))
try:
    inspect.cleandoc(None)
except AttributeError as err:
    print("missing", str(err))
