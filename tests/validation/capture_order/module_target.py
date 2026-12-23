# 模块属性需在参数之前捕获，但不可调用错误应在参数之后出现。
from types import ModuleType


def old(x):
    print("old")


def replacement(x):
    print("next")


def arg():
    print("arg")
    obj.f = replacement
    if mode == 1 or mode == 2:
        raise ValueError("argument")
    return 42


for mode in range(4):
    print("case", mode)
    obj = ModuleType("probe")
    if mode != 1:
        obj.f = old
    if mode == 3:
        obj.f = 5
    try:
        obj.f(arg())
    except TypeError:
        print("TypeError")
    except AttributeError:
        print("AttributeError")
    except ValueError:
        print("ValueError")
