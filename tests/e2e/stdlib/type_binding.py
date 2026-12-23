# type 的真实实参应按源序执行，不能无参返回 None 或多参仅使用首项。
log = []
def mark(x):
    log.append(x)
    return x

for i in range(9):
    log.clear()
    try:
        if i == 0:
            print(type())
        elif i == 1:
            print(type(mark(1)))
        elif i == 2:
            print(type(mark(1), mark(2)))
        elif i == 3:
            print(type(mark(1), mark(2), mark(3)))
        elif i == 4:
            print(type(mark(1), mark(2), mark(3), mark(4)))
        elif i == 5:
            print(type(mark(1), bad=mark(2)))
        elif i == 6:
            print(type(mark(1), bad=mark(2), **{"bad":mark(3)}))
        elif i == 7:
            print(type(*[mark(1)]))
        else:
            T = type
            print(T(mark(1)))
    except Exception as e:
        print(type(e).__name__, str(e))
    print(log)

try:
    type("X", [], {})
except TypeError as e:
    print(str(e))
try:
    type("X", (), [])
except TypeError as e:
    print(str(e))
try:
    type(x=1)
except TypeError as e:
    print(str(e))
try:
    type(*[], **{})
except TypeError as e:
    print(str(e))
try:
    type(*[1, 2], **{})
except TypeError as e:
    print(str(e))

def fail():
    raise ValueError("second argument")

try:
    type(mark(10), fail(), mark(30))
except ValueError as e:
    print(str(e), log)

def g():
    try:
        type((yield "a"), (yield "b"))
    except TypeError as e:
        yield str(e)

it = g()
print(next(it), it.send(2), it.send(3))

# 真实目标不是按名字识别。重复合并必须先报错，不能求值下一组。
def duplicate(fn):
    log.clear()
    try:
        fn(mark(1), **{"a": mark(2)}, **{"a": mark(3)}, c=mark(4))
    except TypeError as e:
        print(str(e), log)

duplicate(type)
log.clear()
try:
    type(mark(1), **{"a": mark(2)}, **{"a": mark(3)}, c=mark(4))
except TypeError as e:
    print(str(e), log)

def ordinary(value, **options):
    return value, options

def unrelated(type):
    return type(1, **{"x": 10}, **{"y": 20})

print(unrelated(ordinary))

log.clear()
try:
    type(0, **{"a": mark(1)}, a=mark(2), b=mark(3), **{"c": mark(4)})
except TypeError as e:
    print(str(e), log)

def modify(source):
    source.clear()
    return 2

source = {"x":1}
try:
    type(0, **source, x=modify(source))
except TypeError as e:
    print(str(e), source)

for i in range(3):
    try:
        if i == 0:
            type(*42)
        if i == 1:
            type(**42)
        if i == 2:
            type(**{1: True})
    except TypeError as e:
        print(str(e))
