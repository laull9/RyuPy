# 裸 __import__ 与保存引用同源；未向构建提供任何外部 Python 环境。
import sys


def resolve(name):
    __import__(name)
    return sys.modules[name]


b = resolve("builtins")
saved = __import__
print(saved is b.__import__, saved(name="builtins") is b, b.len("abc"))
name = "xml.etree.ElementTree"
root = __import__(name)
print(root is sys.modules["xml"], resolve(name) is root.etree.ElementTree)
print(saved(*["xml.etree"], **{"level": 0, "fromlist": ()}) is root)


def shadow(__import__):
    return __import__("shadow")


def identity(x):
    return x


print(shadow(identity))
try:
    __import__("")
except ValueError:
    print("empty")
try:
    saved(12)
except TypeError:
    print("type")
try:
    __import__("_ryupy_unknown_import_target")
except ModuleNotFoundError:
    print("missing")
