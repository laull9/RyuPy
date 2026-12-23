# 显式字典的静态 exec：区分读写命名空间、调用点身份与失败前的部分写入。
events = []
marker = []
g = {"shared": "global", "only_global": marker, "__builtins__": {"supplied": 23}}
l = {"shared": "local"}
def get_g():
    events.append("g")
    return g
def get_l():
    events.append("l")
    return l
print(exec("out = shared; again = out; original = only_global; value = supplied", get_g(), get_l()))
print(events, l["out"], l["again"], l["original"] is marker, l["value"], "out" in g)
fresh = {}
exec("a = 11; b = a", fresh)
print(fresh["a"], fresh["b"], "len" in fresh["__builtins__"])
try:
    exec("first = 4\nsecond = missing\nlast = 3", g, l)
except NameError as error:
    print(str(error), "first" in l, "second" in l, "last" in l)
def shadow(exec):
    return exec("a = 11; b = a", fresh)
def user(body, space):
    return (body, space is fresh)
print(shadow(user))

# 第一次读取 owner.exec 在实参副作用之前，下一次才调用那个替换值。
import fixtures.exec_slot_owner as owner
ns = {}
def put_override():
    owner.exec = user
    return ns
print(owner.apply(put_override), ns["token"])
print(owner.apply(put_override), ns["token"])

# 上下文已读取的真实内建发生替换时，只交还原始字符串和参数，不执行冻结体。
published = fresh["__builtins__"]
canonical = published["exec"]
published["exec"] = user
try:
    print(exec("untouched = 6", fresh), "untouched" in fresh)
finally:
    published["exec"] = canonical
