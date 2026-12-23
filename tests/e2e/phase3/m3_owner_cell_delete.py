# 用户函数、急切推导式与真正闭包的空槽异常不同。重复删除不能破坏共享身份。
def batch(gamma, pairs):
    table = {(u, v): gamma[(u, v)] for u, v in pairs}
    print("table", table)
    del gamma, table
    try:
        del gamma
    except UnboundLocalError as e:
        print("again", str(e))
    try:
        print([[gamma for j in [1]] for i in [0]])
    except UnboundLocalError as e:
        print("eager", str(e))
    gamma = None
    print([gamma for i in [1]])

def owner(item):
    read = lambda: item
    nested = [lambda: item for i in [1]]
    lazy = (item for i in [0])
    def nonlocal_read():
        nonlocal item
        return [item for i in [0]]
    print("initial", read() is item)
    del item
    try:
        print(item)
    except UnboundLocalError as e:
        print("own", str(e))
    for fn in [read, nested[0], nonlocal_read, lambda: next(lazy)]:
        try:
            fn()
        except UnboundLocalError:
            print("wrong owner")
        except NameError as e:
            print("free", str(e))
    item = [7]
    print("rebound", read() is item, nested[0]() is item, nonlocal_read()[0] is item)
    return read

def ordered(a, b):
    if a:
        first = None
    if b:
        second = False
    read = lambda: first
    tail = lambda: second
    try:
        del first, second
    except UnboundLocalError as e:
        print("stop", str(e))
    for fn in [read, tail]:
        try:
            print("kept", fn())
        except NameError:
            print("empty")

def effects(value):
    read = lambda: value
    def index():
        print("key")
        return 1
    items = {}
    try:
        del value, items[index()]
    except KeyError:
        try:
            read()
        except NameError:
            print("committed")

batch({(2, 3): 4}, [(2, 3)])
print("escaped", owner(None)())
ordered(False, True)
ordered(True, False)
ordered(True, True)
effects(0)
