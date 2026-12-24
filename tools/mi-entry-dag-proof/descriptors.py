class Root:
    def __init__(self, value):
        self.data=value
    @property
    def total(self):
        return self.data+1
    @classmethod
    def family(cls):
        return cls
    @staticmethod
    def add(value):
        return value+2
    def method(self):
        return __class__,self.data
    alias=method
class Left(Root):
    pass
class Right(Root):
    @property
    def right(self):
        return self.data*2
class Both(Left,Right):
    pass
class Leaf(Both):
    pass
x=Leaf(9)
m=x.alias
c=x.family
s=x.add
print("mro",Leaf.__mro__==(Leaf,Both,Left,Right,Root,object))
print("values",x.total,x.right,s(5),x.method()[0] is Root)
print("owners",m.__self__ is x,m.__func__ is Root.method,c.__self__ is Leaf,c() is Leaf,s is Root.add)
x.data=12
print("saved",m()[1],x.total,x.right,Leaf.family() is Leaf)
