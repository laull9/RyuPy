# 右值表达式先求值；无效切片不得推进迭代器，有效切片用迭代后的长度归一化。
def replacement(target, values, events):
    events.append("created")

    def generate():
        events.append("advanced")
        target.append(30)
        for item in values:
            yield item

    return generate()


items = [10, 20]
try:
    items[::0] = 42
except ValueError:
    print("zero before non-iterable", items)

events = []
try:
    items[::0] = replacement(items, [99], events)
except ValueError:
    print(events, items)

items = [10, 20]
events = []
items[-1:] = replacement(items, [99], events)
print(events, items)

items = [10, 20]
events = []
items[::2] = replacement(items, [9, 8], events)
print(events, items)

# 自身作为右值时先快照，负步长省略终点不同于显式 -1。
items[::-1] = items
print(items, items[:-1:-1])
