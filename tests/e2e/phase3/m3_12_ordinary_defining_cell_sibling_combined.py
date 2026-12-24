class Root:
    def chain(self):
        return "root"
    def dormant(self):
        return __class__
class Left(Root):
    def chain(self):
        return "left/" + super().chain()
class Right(Root):
    def chain(self):
        return "right/" + super().chain()
class Both(Left,Right):
    def chain(self):
        return "both/" + super().chain()
x=Both()
print("graph",Both.__mro__==(Both,Left,Right,Root,object),type(x) is Both,x.chain())

class Fresh:
    def defining(self):
        return __class__
fresh=Fresh()
print("fresh",fresh.defining() is Fresh)
