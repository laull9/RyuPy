# CPython 的已知成功、真正未命中和用户注册，与私有未实现的不同结果分别锁定。
import codecs
import io


def show(key):
    try:
        print(key, codecs.lookup(key).name)
    except LookupError:
        print(key, "LookupError")
    except NotImplementedError as error:
        print(key, str(error))


for name in ("646", "latin-1", "utf-8-sig", "Example / Unregistered+42"):
    show(name)


def search(normalized):
    if normalized == "example_unregistered_42":
        print("hook", normalized)
        return codecs.lookup("ascii")


try:
    codecs.register(search)
except AttributeError:
    print("register absent")
show("Example / Unregistered+42")
codec = codecs.lookup("utf-8")
try:
    print("ignore", codec.encode("A", "ignore")[0].hex())
except NotImplementedError as error:
    print(str(error))
try:
    print("firstline", codec.streamreader(io.BytesIO(b"AB")).read(1, -1, True))
except NotImplementedError as error:
    print(str(error))
