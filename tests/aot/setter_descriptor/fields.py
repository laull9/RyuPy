# 独立场景：同类不同 key 的数据写入、继承、字典别名替换、失败前副作用和同站点重绑。
from functools import cached_property

calls = []

class Setter:
    def __init__(self, name):
        self.name = name

    def __set__(self, obj, value):
        calls.append(self.name)
        state = obj.__dict__
        if value == "stop":
            state["marker"] = True
            raise ValueError("stop")
        state[self.name] = value
        if "total" in state:
            del state["total"]
        return 99

class Bucket:
    price = Setter("price")
    quantity = Setter("quantity")

class Order(Bucket):
    @cached_property
    def total(self):
        calls.append("total")
        return self.price * self.quantity

def change(obj, value):
    obj.price = value
    return obj.price

plain = Bucket()
print(plain.price is Bucket.price)
print(change(plain, None) is None, plain.__dict__["price"] is None)
print(change(plain, 5), plain.__dict__ is plain.__dict__)

order = Order()
old = order.__dict__
order.quantity = 3
print(change(order, 7), order.total, order.total)
old["price"] = 9
print(order.price, order.total)
object.__setattr__(order, "price", 11)
print(order.total, old["total"])
try:
    change(order, "stop")
except ValueError as error:
    print(str(error), old["marker"], order.price, order.total)
try:
    del order.price
except AttributeError as error:
    print(str(error), order.price)
other = {"quantity": 4}
order.__dict__ = other
print(order.price is Bucket.price, order.__dict__ is other)
print(change(order, 10), order.total, old["price"])
saved = Bucket.price
Bucket.price = 23
print(change(order, 2), order.total)
Bucket.price = saved
print(change(order, 6), order.total)
print(calls)

# 同一写站点改绑到异名字典键；没有隐式同名写入。直接字典赋值不重新进入 setter。
Bucket.price = Setter("rebate")
print(change(order, 88), other["rebate"], order.price)
other["price"] = 3
print(order.price, other["rebate"])
try:
    order.__dict__ = 7
except TypeError:
    print(order.__dict__ is other, order.price)
