# 含异常处理的帧：部分删除无回滚，未触及后缀，异常路径和恢复路径都读取真实槽。
def recover(value, suffix):
    alias = value
    yield "start"
    try:
        del value, missing, suffix
    except UnboundLocalError as exc:
        yield str(exc), suffix, alias
    try:
        print(value)
    except UnboundLocalError as exc:
        yield str(exc)
    missing = 1
    value = yield "send"
    yield value, alias, suffix
    try:
        del missing, missing, suffix
    except UnboundLocalError:
        yield suffix
    try:
        del missing
    except UnboundLocalError:
        yield "still missing"
    missing = None
    yield missing, suffix

g = recover([7], 8)
print(next(g))
print(next(g))
print(next(g))
print(next(g))
print(g.send(9))
print(list(g))

def repeat(value):
    for i in [1, 2]:
        try:
            yield value
        except UnboundLocalError:
            value = i
            yield value
        del value

print(list(repeat(0)))

# 挂起点注入异常或 close，执行流绕过重绑；禁止沿用直线末端的赋值事实。
def edge(x):
    try:
        del x
        yield 1
        x = 42
    except ValueError:
        try:
            yield x
        except UnboundLocalError:
            yield "caught"
    try:
        yield x
    except UnboundLocalError:
        yield "after"

g = edge(9)
print(next(g), g.throw(ValueError("stop")), list(g))

def choice(x):
    try:
        del x
        yield 1
        x = 42
    finally:
        try:
            print(x)
        except UnboundLocalError:
            print("gone")

g = choice(10)
print(next(g))
g.close()

def partial(x):
    yield "start"
    try:
        del x, y
        x = 1
    except UnboundLocalError:
        try:
            print(x)
        except UnboundLocalError:
            yield "gone"
    yield "done"

print(list(partial(3)))
