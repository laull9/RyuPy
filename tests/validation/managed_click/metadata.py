def first():
    def leaf(value):
        return value + 1
    return leaf
def second():
    def leaf(value):
        return value + 2
    return leaf
def leaf__cil_0(value):
    return value + 3
def first_gen():
    def values():
        yield 11
    return values
def second_gen():
    def values():
        yield 22
    return values
a = first()
b = second()
u = first_gen()
v = second_gen()
print(a is not b, u is not v, a(10), b(10), leaf__cil_0(10))
print(a.__name__, b.__name__, u.__name__, v.__name__)
print(a.__qualname__, b.__qualname__, u.__qualname__, v.__qualname__)
print(next(u()), next(v()))
for f in [a, b, u, v]:
    try:
        print("code", f.__code__.co_name)
    except AttributeError:
        print("code unsupported")
    except NotImplementedError:
        print("code not implemented")
for g in [u(), v()]:
    try:
        print("gen", g.__name__, g.__qualname__, g.gi_code.co_name)
    except AttributeError:
        print("gen unsupported")
    except NotImplementedError:
        print("gen not implemented")
