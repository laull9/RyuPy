class __Owner:
    __count = 4

    @classmethod
    def next(cls):
        cls.__count += 1
        return cls.__count

    def __init__(self, __token):
        self.__token = __token

    def __hidden(self):
        return self.__token, self.__count

    def inspect(self):
        return self.__hidden()

    def make(self):
        def callback(*args, __wrapper=None, **kwargs):
            return __wrapper, args, kwargs, self.__token
        callback.__kwdefaults__["_Owner__wrapper"] = 3
        return callback

    def untouched(self, **kw):
        return kw


class Child(__Owner):
    __count = 100
    def __hidden(self):
        return "other", self.__count
    def own(self):
        return self.__hidden()


class ___:
    def set(self):
        self.__name = 3


a = __Owner(9)
b = Child(11)
print("scope", a.next(), b.next(), a.inspect(), b.inspect(), b.own())
print("dict", "__count" in __Owner.__dict__, __Owner._Owner__count, Child._Child__count)
print("binding", __Owner._Owner__hidden.__name__, Child._Child__hidden.__name__)
print("literal", hasattr(a, "__token"), getattr(a, "_Owner__token"), a.untouched(__keyword=7))
callback = b.make()
print("kw", callback(), callback(1, __wrapper=2), callback(3, _Owner__wrapper=7))
empty = ___()
empty.set()
print("bare", empty.__name)
