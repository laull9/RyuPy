# 推导式内写入真实定义者。循环变量不能泄漏，已完成的写入不回滚。
def keys(rows):
    optional = set()
    many = set()
    k = "outer"
    table = {
        optional.add(val := k[:-1]) or val
        if (last := k[-1]) == "?"
        else many.add(val := k[1:-1]) or val
        if last == "]"
        else k: n
        for k, n in rows
    }
    print(table, val, last, k, sorted(optional), sorted(many))

def filters(rows):
    item = "before"
    key = "outer"
    probe = lambda: item
    result = {item: probe() is item for key in rows if key and (item := key[0]) is not None}
    print(result, item, key)
    return probe

def nested():
    try:
        print([x for skip in [1]])
    except UnboundLocalError:
        print("sibling")
    try:
        print([[(x := x + 1) for j in [1]] for i in [1]])
    except UnboundLocalError:
        print("nested")
    x = 1
    print([[(x := x + j) for j in [1, 2]] for i in [1, 2]], x)
    print(sorted({(x := i) for i in [1, 2, 1]}), x)
    print([(z := i) for i in []])
    try:
        print(z)
    except UnboundLocalError:
        print("empty")

def interrupted():
    state = []
    def read():
        return state
    try:
        print([(state := 6 // k) for k in [1, 3, 0, 2]])
    except ZeroDivisionError:
        print("committed", read(), state)
    state = [7]
    print(read() is state)

keys([("a?", 3), ("[b]", 4), ("c", 5)])
print(filters([])())
print(filters([["a"], [], ["b"], [None]])())
nested()
interrupted()
