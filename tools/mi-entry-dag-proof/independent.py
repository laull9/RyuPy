class First:
    def choose(self):
        return "first"
class Second:
    def choose(self):
        return "second"
    def payload(self):
        return 7
class Join(First,Second):
    def join(self):
        return super().choose()
class Tail(Join):
    def joined(self):
        return self.join()
class Side(Second):
    def choose(self):
        return "side"
class Cross(Tail,Side):
    pass
class Reverse(Second,First):
    pass
a=Cross()
b=Reverse()
print("order",Cross.__mro__==(Cross,Tail,Join,First,Side,Second,object),Reverse.__mro__==(Reverse,Second,First,object))
print("calls",a.choose(),a.joined(),a.payload(),b.choose(),b.payload())
print("identity",type(a) is Cross,issubclass(Cross,Second),issubclass(Reverse,Join),Cross.payload is Second.payload)
