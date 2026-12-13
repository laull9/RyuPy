# 查找缺失方法必须先抛 AttributeError，不能求值实参。
class C:
    pass


def arg():
    print("arg")
    raise ValueError("bad")


obj = C()
try:
    obj.f(arg())
except AttributeError:
    print("AttributeError")
except ValueError:
    print("ValueError")
