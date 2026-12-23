# 两次字符串编译的代码/常量独立；同一次编译创建两个闭包，函数对象不同，代码对象共享。
def create(fn, g, l):
    return fn("def maker():\n    def inner():\n        return (1000, 'not interned!')\n    return inner\ndef dynamic(n):\n    return (n, 1000)\ndef amount():\n    return 1000\ndef current():\n    return key", g, l)
invoke = exec
one_g = {"key": 16}
two_g = {"key": 41}
one_l = {}
two_l = {}
create(invoke, one_g, one_l)
create(invoke, two_g, two_l)
f = one_l["maker"]()
h = one_l["maker"]()
other = two_l["maker"]()
print("nested-code", f is h, f.__code__ is h.__code__, f.__code__ is other.__code__)
f.__name__ = "renamed"
print("origin", f.__code__.co_name, f.__code__.co_filename)
print("tuple", f() is h(), f() is other(), f()[0] is one_l["amount"](), f()[1] is other()[1])
print("dynamic", one_l["dynamic"](1) is one_l["dynamic"](1))
one_g["key"] = 17
print("globals", f.__globals__ is one_g, other.__globals__ is two_g, one_l["current"](), two_l["current"](), "maker" in one_g)
