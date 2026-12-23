# 在公开标准流上验证；CPython 的 stdout 单独固定为 UTF-8:strict。
import sys


class Text(str):
    def __str__(self):
        raise AssertionError("coercion")

    def __len__(self):
        raise AssertionError("length")

    def encode(self, *args):
        raise AssertionError("custom encode")


write = sys.stdout.write
lines = sys.stdout.writelines
print(sys.stdout.errors)
print("count", write(Text("尾😀")), write("😀"), write(""))
print("lines", lines((Text("x"), "字")) is None)
events = []


def inputs():
    events.append(1)
    yield Text("prefix")
    events.append(2)
    yield 17
    events.append(3)
    yield "lost"


try:
    lines(inputs())
except TypeError as err:
    print("caught", str(err), events)
for item in (b"", None):
    try:
        write(item)
    except TypeError as err:
        print(str(err))

for bad in (chr(0xd800), chr(0xdc80), chr(0xd83d) + chr(0xde00)):
    value = Text("😀" + bad)
    try:
        lines(("kept", value, "lost"))
    except UnicodeEncodeError as err:
        print(str(err), err.args[1] is value, err.args[2], err.args[3])
print("done", write(Text("ok")))
