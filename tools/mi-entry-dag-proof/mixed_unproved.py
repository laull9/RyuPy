class A: pass
class B: pass
class First(A,B): pass
class Leaf(First): pass
Alias=A
class Other(Alias,B): pass
print("valid",Leaf.__mro__==(Leaf,First,A,B,object),Other.__mro__==(Other,A,B,object))
