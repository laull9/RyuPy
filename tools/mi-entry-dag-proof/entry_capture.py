value=['old']
class A: pass
class B: pass
class Pair(A,B):
    captured=value
class Leaf(Pair): pass
print("capture",Leaf.captured is value,Leaf.captured)
