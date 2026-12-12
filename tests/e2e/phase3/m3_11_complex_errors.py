# 无隐式丢弃虚部或可变属性。
for args in [(None,), (1, None), ("2", 3), (3, "2"), (1, 2, 3)]:
    try:
        print(complex(*args))
    except TypeError as error:
        print(str(error))
try:
    complex(x=1)
except TypeError as error:
    print(str(error))
try:
    complex(1, real=2)
except TypeError as error:
    print(str(error))
v = complex(1, 3)
for convert in [int, float]:
    try:
        print(convert(v))
    except TypeError:
        print("no real conversion")
try:
    v.real = 4
except AttributeError as exc:
    print(str(exc), v)
try:
    del v.imag
except AttributeError as exc:
    print(str(exc), v)
