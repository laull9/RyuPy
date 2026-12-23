# 同步退栈：保留替换异常身份、回调所见三元组和隐式链，异常后继续执行。
from contextlib import ExitStack

body = ValueError("body")
first = TypeError("first")
second = RuntimeError("second")

def replace_first(kind, value, tb):
    print("first", kind is ValueError, value is body, tb is body.__traceback__, tb is not None)
    raise first

def replace_second(kind, value, tb):
    print("second", kind is TypeError, value is first, tb is first.__traceback__, tb is not None)
    raise second

def note(kind, value, tb):
    print("note", kind is None, value is None, tb is None)

def suppress(kind, value, tb):
    print("suppress", kind is TypeError, value is first, tb is not None)
    return True

try:
    with ExitStack() as stack:
        stack.push(note)
        print(stack.push(replace_second) is replace_second)
        stack.push(replace_first)
        raise body
except RuntimeError as final:
    print(final is second, final.__context__ is first, first.__context__ is body)
print(stack.close())

body = ValueError("again")
first = TypeError("again")
with ExitStack() as stack:
    stack.push(note)
    stack.push(suppress)
    stack.push(replace_first)
    raise body

def fail(error):
    print("fail", str(error))
    raise error

stack = ExitStack()
stack.push(note)
stack.callback(fail, RuntimeError("last"))
stack.callback(fail, TypeError("earlier"))
try:
    stack.close()
except RuntimeError as final:
    print("no ambient", final.__context__ is None)
stack.close()

def interrupt(kind, value, tb):
    print(kind is KeyboardInterrupt, tb is not None)
    return True

with ExitStack() as stack:
    stack.push(interrupt)
    stack.callback(fail, KeyboardInterrupt("interrupt"))
print("done")
