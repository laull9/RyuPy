class Outer:
    __level = 'outer'
    class Inner:
        __level = 'inner'
        def read(self):
            return self.__level
print(Outer._Outer__level, Outer.Inner._Inner__level, Outer.Inner().read())
