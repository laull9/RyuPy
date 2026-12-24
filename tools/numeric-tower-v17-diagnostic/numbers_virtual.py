import numbers
class Convertible:
    def __int__(self):
        print("int callback")
        return 5
    def __index__(self):
        print("index callback")
        return 6
    def __float__(self):
        print("float callback")
        return 7.0
    def __complex__(self):
        print("complex callback")
        return complex(8)
class Integral:
    pass
class Tag:
    pass
class Leaf(Tag, Convertible):
    pass
x=Leaf()
print("before",isinstance(x,numbers.Number),issubclass(Leaf,numbers.Integral),isinstance(Integral(),numbers.Integral))
print("register",numbers.Integral.register(Convertible) is Convertible)
print("after",isinstance(x,numbers.Number),isinstance(x,numbers.Real),isinstance(x,numbers.Integral),issubclass(Leaf,numbers.Integral))
print("mro",numbers.Integral in Leaf.__mro__, numbers.Number in Leaf.__mro__)
class Direct(numbers.Number):
    pass
print("physical", isinstance(Direct(),numbers.Number),issubclass(Direct,numbers.Number),numbers.Number in Direct.__mro__)
