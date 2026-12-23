# 无处理器的快帧：删除先于暂停，重绑后别名仍指向旧对象。
def items(value):
    first = [1]
    mid = [2]
    last = value
    last.extend(mid)
    alias = last
    del first, mid, last, value
    value = yield alias
    yield value, alias
    del value
    yield alias
    yield value

source = [3]
g = items(source)
print(source)
print(next(g) is source, source)
print(g.send(None))
print(next(g) is source)
try:
    next(g)
except UnboundLocalError as exc:
    print(str(exc))
print(next(g, "closed"))

def shared(param):
    old = param
    yield old
    del param
    yield old
    del param

a = shared(0)
b = shared(False)
print(next(a), next(b), next(a))
try:
    next(a)
except UnboundLocalError as exc:
    print(str(exc))
print(next(b))
