"""整数试验附加对照；真实类型、保存的描述符和同名假类型都走源码调用。"""
class Number(int):
    pass


x = Number(-1)
saved = int.__index__
print(saved(x), int.__index__(x), int.__int__(x), int.__hash__(x))
print(type(int.__new__(Number, 6)) is Number, int.__index__(True))


class Pretend:
    def __index__(self):
        print("unexpected callback")
        return 5


try:
    int.__index__(Pretend())
except TypeError:
    print("rejected receiver")

try:
    int.__new__(bool, 1)
except TypeError:
    print("rejected bool")
