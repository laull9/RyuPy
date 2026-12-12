# BytesIO.read1：保存方法，任意负值/None 和混合游标；不对磁盘文件缓冲边界作推定。
import io


class Size:
    def __index__(self):
        print("index")
        return 2


class Bad:
    def __index__(self):
        return "bad"


class Fail:
    def __index__(self):
        raise ValueError("user index")


b = io.BytesIO(b"abc\x00de")
take = b.read1
print(take.__self__ is b, take.__name__, take.__qualname__, take == b.read1)
print(take(False), take(True), take(Size()), b.tell(), take(1), take(-2), take())
b.seek(1)
print(take(None), take(1))
b.seek(0)
print(take(1 << 50), b.tell())
for size in ["x", Bad(), Fail(), 1 << 100]:
    try:
        take(size)
    except Exception as exc:
        print(type(exc).__name__, str(exc))
try:
    take(size=3)
except TypeError as exc:
    print(str(exc))
try:
    b.read1(1, 2)
except TypeError as exc:
    print(str(exc))
b.close()
for size in ["x", Size(), 0]:
    try:
        take(size)
    except Exception as exc:
        print(type(exc).__name__, str(exc))
print(hasattr(io.StringIO(), "read1"))
mix = io.BytesIO(b"AB\n" + b"x" * 20000)
print(mix.read(1), mix.readline(), len(mix.read1(7000)), mix.tell())
print(len(mix.read1()), mix.read1(1))
mix.seek(21000)
print(mix.read1(-2), mix.tell())
