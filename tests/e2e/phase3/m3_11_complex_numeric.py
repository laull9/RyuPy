# 一等构造器和别名必须取真实的规范类型；数组转换也通过字典取值后调用。
import builtins
print(complex is builtins.complex)
kinds = {"f": float, "c": complex, "i": int}
ctor = kinds["c"]
z = ctor(3, imag=-4)
print(ctor is complex, type(z) is ctor, z.__class__ is ctor, ctor.__name__, ctor.__module__)
print(isinstance(z, complex), isinstance(1, complex), issubclass(ctor, object), callable(ctor))
print(z, z.real, z.imag, abs(z), bool(z), bool(ctor()))
print(ctor(z) is z, +z is z, -z, z.conjugate(), z.__complex__() is z)
print(ctor(imag=-0.0), ctor(-0.0), ctor(-0.0, -0.0), ctor(-0.0, 2))
print(ctor(False, True), ctor(real=1.25), ctor(z, ctor(2, 3)))
print(ctor(1e16, 1e-5), repr(ctor(0, 1.25)), str(ctor(0.5, -2.25)))
print([kinds[t](v) for t, v in [("c", z), ("c", 0.75), ("c", True)]])
def shadow(complex):
    return complex(9)
print(shadow(str), type(shadow(int)) is int)
