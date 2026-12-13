# 同一站点依次命中、缺失、变更布局与别名，不打印代理码点。
def step(d, key):
    d[key] = d.get(key, 0) + 1


def observe(d, key):
    d[key] = d.get(key, 0) + 1
    return locals()['key'] is key


class Row:
    def __init__(self, user, action):
        self.user = user
        self.action = action


def consume(d, row):
    key = (row.user, row.action)
    d[key] = d.get(key, 0) + 1
    return key


values = {}
alias = values
row = Row("\ud800\udc00", "x")
first = consume(values, row)
next_key = consume(alias, row)
row.extra = "layout"
row.user = "\U00010000"
ordinary = consume(alias, row)
del row.extra
row.user = "y"
row.action = "\ud800\udc00"
other = consume(values, row)
row.action = "\U00010000"
scalar = consume(alias, row)
print("distinct", len(values), values[first], values[ordinary], values[other], values[scalar])
print("identity", next(iter(values)) is first, first is next_key, first == next_key)
print("locals", observe(values, ordinary))
del row.action
try:
    consume(values, row)
except AttributeError:
    print("missing", len(alias), values[ordinary])
del alias[first]
step(values, next_key)
print("reinsert", values[next_key], list(values)[-1] is next_key)
values[next_key] = True
step(values, first)
print("bool", values[first], type(values[first]).__name__)
values[next_key] = 9223372036854775807
step(alias, first)
print("overflow", values[first])


class Replace:
    def __add__(self, value):
        print("replace", value)
        del alias[next_key]
        alias[first] = 100
        return 41


values[first] = Replace()
step(alias, next_key)
print("alias", values[next_key], list(alias)[-1] is first)


class Refuse:
    def __add__(self, value):
        print("refuse", value)
        raise ValueError("blocked")


old = Refuse()
values[first] = old
try:
    step(alias, first)
except ValueError:
    print("unchanged", values[first] is old)


class Key:
    def __hash__(self):
        print("hash")
        return 7

    def __eq__(self, other):
        print("eq")
        return True


table = {}
step(table, Key())
step(table, Key())
print("keys", list(table.values()))
