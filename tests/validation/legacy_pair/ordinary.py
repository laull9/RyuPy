class Left:
    def read(self):
        return 31
class Right:
    def read(self):
        return 47
class Pair(Left, Right):
    pass
print(Pair.__base__ is Left,Pair.__mro__ == (Pair,Left,Right,object),Pair().read())
