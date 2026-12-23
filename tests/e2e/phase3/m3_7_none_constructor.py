# Reduction protocols may return type(None) and the empty argument tuple.
factory = type(None)
print(factory.__module__, factory.__name__, factory.__qualname__)
print(None.__class__ is factory, callable(factory), callable(None))
print(factory() is None, isinstance(None, factory), isinstance(0, factory))


class NoneType:
    def __reduce__(self, constructor=type(None), args=()):
        return constructor, args


obj = NoneType()
print(type(obj) is NoneType, isinstance(obj, factory), issubclass(NoneType, factory))
constructor, arguments = obj.__reduce__()
print(constructor is factory, constructor(*arguments) is None, constructor(**{}) is None)
events = []


def argument(x):
    events.append(x)
    return x


try:
    raise ValueError("before")
except ValueError as cause:
    try:
        factory(argument(1))
    except TypeError as e:
        print(str(e), e.__context__ is cause)
    try:
        factory(key=argument(2))
    except TypeError as e:
        print(str(e), e.__context__ is cause)
    try:
        factory(argument(3), key=argument(4))
    except TypeError as e:
        print(str(e), e.__context__ is cause)
print(events, factory() is None)
