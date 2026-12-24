# 普通Legacy真实模块对象公开函数值：当前调用冻结身份，下次读取新对象。
import sys

events = []
def target(a, /, b=20, *rest, flag=30, **named):
    events.append("original")
    return a, b, rest, flag, named

def replacement(*args, **kwargs):
    events.append("replacement")
    return "new", args, kwargs

def direct(a, b):
    return target(a, b, 3, flag=4, extra=5)

def positional(first, second):
    return target(first, second)

owner = sys.modules["__main__"]
saved = owner.target
assert saved is target
print(direct(1, 2), events)
events.clear()
owner.target = replacement
assert owner.target is replacement
print(direct(1, 2), events)
print(positional(6, 7), events)
owner.target = saved
owner.target = owner.target
events.clear()
print(direct(1, 2), events)

def effect(value):
    events.append("write")
    owner.target = replacement
    return value

def failure():
    events.append("raise after write")
    owner.target = replacement
    raise marker

class Stop(Exception):
    pass
marker = Stop("argument")
events.clear()

def frozen():
    x = "first"
    return target(x, effect("second"), flag=(x := "updated"))

print(frozen(), events)
events.clear()
print(positional(8, 9), events)
owner.target = saved
events.clear()
try:
    target(failure(), 9)
except Stop as caught:
    assert caught is marker
    print("failed before target", events)
else:
    raise AssertionError("lost argument error")
events.clear()
print(positional(8, 9), events)

# 非可调用替代仍先实际求值实参，再交给原动态绑定错误。
owner.target = 71
events.clear()
def record(value):
    events.append(value)
    return value
try:
    target(record("one"), record("two"))
except TypeError:
    print("noncallable", events)
else:
    raise AssertionError("ignored public value")

# 原定义的参数绑定并不适用于实际替代函数。
def different(a, b, *, tag):
    return a, b, tag
owner.target = different
events.clear()
try:
    positional(1, 2)
except TypeError:
    print("replacement binding", events)
else:
    raise AssertionError("old defaults")
owner.target = saved
events.clear()
print(positional(8, 9), events)
