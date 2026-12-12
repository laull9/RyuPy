# 同步退出栈：入口预先绑定，失败不登记，转移所有权，回调不能抑制。
from contextlib import ExitStack, contextmanager

class Resource:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        print("enter", self.name)
        if self.name == "fail":
            raise ValueError("failed to enter")
        return "acquired"

    def __exit__(self, kind, exc, tb):
        print("exit", self.name, kind is None, exc is None, tb is None)
        return self.name == "suppress"

def record(name, count=1):
    print("callback", name, count)
    return True

@contextmanager
def managed():
    print("managed enter")
    try:
        yield 42
    finally:
        print("managed exit")

stack = ExitStack()
print(type(stack) is ExitStack, isinstance(stack, ExitStack))
with stack as active:
    print(active is stack)
    print(stack.callback(record, "first", count=3) is record)
    print(stack.enter_context(Resource("normal")))
    print(stack.enter_context(managed()))
    try:
        stack.enter_context(Resource("fail"))
    except ValueError as error:
        print(str(error))
    pushed = Resource("push only")
    print(stack.push(pushed) is pushed)
    other = stack.pop_all()
    stack.callback(record, "new stack")
print("transferred")
print(other.close(), other.close())
stack.callback(record, "reuse")
stack.close()

def push_more():
    print("more")
    stack.callback(record, "added during close")

stack.callback(record, "bottom")
stack.callback(push_more)
stack.close()
try:
    with stack:
        stack.callback(record, "cannot suppress")
        raise ValueError("body")
except ValueError as error:
    print("escaped", str(error))

with stack:
    stack.push(Resource("observer"))
    stack.push(Resource("suppress"))
    stack.enter_context(Resource("inner"))
    raise ValueError("suppressed")

try:
    stack.enter_context(1)
except TypeError as error:
    print(str(error))

def changed(self, kind, value, tb):
    print("changed")

r = Resource("frozen")
r.__exit__ = 42
with stack:
    stack.push(r)
    print(stack.enter_context(r))
    Resource.__exit__ = changed
    stack.push(r)
