# 同名类不能按名称冒充真实数值根；用运行时类型读取避免词法遮蔽。
integer = type(0)
boolean = type(False)


class int:
    def __index__(self):
        return 8


class bool:
    pass


for root, base in ((integer, object), (boolean, integer)):
    print(root.__name__, root.__module__, root.__base__ is base)
    print(root.__bases__ is root.__bases__, root.__bases__[0] is base)
    print(root.__mro__ is root.__mro__, root.__mro__[0] is root,
          root.__mro__[1] is base, root.__mro__[-1] is object)

for fake, root in ((int, integer), (bool, boolean)):
    value = fake()
    print(type(value) is fake, isinstance(value, fake), isinstance(value, root), issubclass(fake, root))
    try:
        print(isinstance(value, (root, 0)))
    except TypeError:
        print('not numeric')

print(isinstance(True, integer), isinstance(False, boolean), isinstance(1, boolean))
print(isinstance(1 << 100, integer), isinstance(1.0, integer), isinstance(1, (integer, 0)))
print(integer(int()), isinstance(int(), integer))
