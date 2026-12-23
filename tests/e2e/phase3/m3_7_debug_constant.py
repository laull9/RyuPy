# __debug__ 是 Python 编译期常量，与宿主编译模式无关。
print(__debug__ is True, not __debug__)

class Flags:
    enabled = __debug__

def choose(flag=__debug__):
    if __debug__:
        return flag
    return False

print(Flags.enabled, choose(), choose(False))
print({"__debug__": False}["__debug__"], __debug__)
