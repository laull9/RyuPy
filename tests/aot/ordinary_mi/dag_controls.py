"""几何不同的普通有向无环类图；只产生 Python 源码和 CPython 对照，不决定编译资格。"""
def graph(kind):
    if kind.startswith("cross"):
        order="Left,Right" if kind=="cross" else "Right,Left"
        return {"roots":"""class Color:
    def path(self): return 'color/' + super().path()
class Ink:
    def path(self): return 'ink'
""","left":"from roots import Color,Ink\nclass Left(Color,Ink):\n    def path(self): return 'left/' + super().path()\n",
            "right":"from roots import Ink\nclass Right(Ink):\n    def path(self): return 'right/' + super().path()\n",
            "leaf":"from left import Left\nfrom right import Right\nclass Join("+order+"):\n    pass\nclass Child(Join): pass\n",
            "entry":"""from leaf import Child,Join
from roots import Color,Ink
from left import Left
from right import Right
print('bases',Child.__bases__==(Join,), Join.__bases__==("""+order+"""))
print('path',Child().path())
print('mro',Child.__mro__==("""+("Child,Join,Left,Color,Right,Ink,object" if kind=="cross" else "Child,Join,Right,Left,Color,Ink,object")+"""))
print('identities',issubclass(Child,Ink),isinstance(Child(),Color))
def change(self): return 'changed'
Ink.path=change
print('after',Child().path())
"""}
    if kind=="local":
        return {"nodes":"""class Mark:
    def phrase(self): return 'mark/' + super().phrase()
class End:
    def phrase(self): return 'end'
class Mid(Mark,End):
    pass
class Leaf(Mid):
    pass
""","entry":"""from nodes import Mark,End,Mid,Leaf
x=Leaf()
print('mro',Leaf.__mro__==(Leaf,Mid,Mark,End,object))
print('path',x.phrase())
print('where',Mid.__bases__==(Mark,End),Leaf.phrase is Mark.phrase)
"""}
    if kind in ("contradict","repeat"):
        return {"nodes":"class A: pass\nclass B: pass\nclass X(A,B): pass\nclass Y(B,A): pass\n",
            "bad":"from nodes import A,X,Y\nclass Bad("+("X,Y" if kind=="contradict" else "A,A")+"): pass\n",
            "entry":"""import sys
for i in (1,2):
    try: import bad
    except TypeError as e:
        print(i,type(e).__name__,('duplicate' in str(e)),('MRO' in str(e)),'bad' in sys.modules)
from nodes import A,B,X,Y
print('still',X.__mro__==(X,A,B,object),Y.__mro__==(Y,B,A,object))
"""}
    raise ValueError(kind)

def graph_extra(kind):
    if kind=="three":
        return {"family":"""class Red:
    def value(self): return 'R' + super().value()
class Green:
    def value(self): return 'G' + super().value()
class Blue:
    def value(self): return 'B'
class Mix(Red,Green,Blue): pass
class Child(Mix): pass
""", "entry":"""from family import Red,Green,Blue,Mix,Child
print(Child().value(),Mix.__bases__==(Red,Green,Blue),Child.__mro__==(Child,Mix,Red,Green,Blue,object))
"""}
    if kind in ("capture_before","capture_after"):
        d={"bases":"class Mark:\n    def sign(self): return 'original'\nclass End: pass\n",
           "decoy":"class Mark:\n    def sign(self): return 'other'\nclass Other: pass\nclass Dummy(Mark,Other): pass\n",
           "switch":"import bases,decoy\nbases.Mark=decoy.Mark\n",
           "use":"from bases import Mark as First,End as Last\n"+("import switch\n" if kind=="capture_before" else "")+"class Pair(First,Last): pass\n",
           "entry":("import switch\n" if kind=="capture_after" else "")+"from use import Pair\nfrom decoy import Mark,Dummy\nprint(Pair().sign(),Pair.__bases__[0] is Mark,Dummy.__bases__[0] is Mark)\n"}
        return d
    if kind.startswith("unknown_"):
        source={"decorator":"def wrap(c):\n    print('decorate',c.__name__)\n    return c\n@wrap\nclass A: pass\n","factory":"def make():\n    print('make')\n    class Local: pass\n    return Local\nA=make()\n","layout":"class A(list): pass\n"}[kind[8:]]
        return {"bases":source+"class B: pass\n","nodes":"from bases import A,B\nclass C(A,B): pass\n","entry":"from nodes import C\nprint(C.__name__)\n"}
    return graph(kind)
