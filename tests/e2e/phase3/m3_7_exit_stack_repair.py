# 先抑制再抛出时，旧异常不应复活；只测试 push 的返回值真值。
from contextlib import ExitStack

def suppress(t, v, b):
    print("suppress", t is ValueError, v is original)
    return True

def replace(t, v, b):
    print("replacing", t is None, v is None, b is None)
    raise RuntimeError("new")

def observe(t, v, b):
    print("observe", v.__context__ is None, b is not None)

original = ValueError("body")
try:
    with ExitStack() as s:
        s.push(observe)
        s.push(replace)
        s.push(suppress)
        raise original
except RuntimeError as e:
    print("outer", e.__context__ is None)

class Trap:
    def __bool__(self):
        print("truth")
        raise ValueError("truth")

def tricky(t, v, b):
    print("tricky")
    return Trap()

def plain():
    print("plain")
    return Trap()

with ExitStack() as s:
    s.push(suppress)
    s.push(tricky)
    s.callback(plain)
print("cleared")
