# 赋值表达式：同一槽在参数、比较和嵌套表达式中的读取都是当时的快照。
events = []
value = "global"

def mark(obj):
    events.append(obj)
    return obj

def probe(on):
    try:
        print(value)
    except UnboundLocalError:
        print("local")
    print(on and (value := mark([])) is not None)
    try:
        print(value is events[-1])
    except UnboundLocalError:
        print("skipped")
    print(len(events))

def alias(item):
    print(item, (item := 2), (item := 3), item)
    print(item < (item := 4) < (item := 5), item)
    print((item := 6) + (item := 7), item)
    box = []
    print((a := (b := box)) is box, a is b)
    print((item := None) is None, item)
    print((item := 0) or (item := 8), item)
    print((item := 9) or (item := mark(10)), item, len(events))

def fail():
    raise ValueError("halt")

def order():
    old = []
    slot = old
    try:
        print(slot := fail())
    except ValueError:
        print(slot is old)
    try:
        print((slot := 41), fail())
    except ValueError:
        print(slot)
    while (step := slot - 1) > 38:
        slot = step
    print(step, slot)

def typed(a: int) -> int:
    return a + (a := 3)

probe(False)
probe(True)
print(value)
alias(1)
order()
print(typed(10))
