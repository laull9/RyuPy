# 惰性生成器表达式：真正的关键是外层槽从未提前写入。
events = []
def pair(value):
    events.append(value)
    if value == "fail":
        raise ValueError("halt")
    return [value], [value]

def make(rows):
    def read():
        return held
    g = (((k, (held := pair(v))[0]), (k, held[1])) for k, v in rows if v)
    try:
        print(held)
    except UnboundLocalError:
        print("owner empty")
    return g, read

def report(fn):
    try:
        print(fn())
    except UnboundLocalError:
        print("wrong local")
    except NameError:
        print("free empty")

g, read = make([("a", 0), ("b", 2), ("c", 3)])
print(events)
report(read)
first = next(g)
print(events, first[0][1] is read()[0], first[1][1] is read()[1])
old = read()
second = next(g)
print(events, old is read(), second[0][1] is read()[0], old)
g.close()
print(read())

h, other = make([("skip", 5)])
h.close()
report(other)
print(events)

t, current = make([("x", 6), ("y", 7)])
next(t)
try:
    t.throw(ValueError("stop"))
except ValueError as exc:
    print(exc, current(), events)

f, saved = make([("ok", 8), ("bad", "fail")])
next(f)
try:
    next(f)
except ValueError as exc:
    print(exc, saved(), events)
print(read(), current())

def uninitialized():
    return ((x := x + i) for i in [1])

report(lambda: next(uninitialized()))
