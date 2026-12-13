class __Caps:
    def put(self, __arg):
        __local = __arg + 3
        self.__value = __local
        return self.__value
c = __Caps()
print(c.put(_Caps__arg=4), getattr(c, "_Caps__value"), hasattr(c, "__value"))
