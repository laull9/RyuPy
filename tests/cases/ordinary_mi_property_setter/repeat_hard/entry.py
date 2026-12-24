from shapes import Root
from leaf import Both,Desc
x=Desc()
y=Desc(9)
print("same getter",Root.original.fget is Root.middle.fget,Root.middle.fget is Root.current.fget,Root.current is Root.cell,Desc.cell is Root.cell)
print("setter versions",Root.original.fset is None,Root.middle.fset is not None,Root.current.fset is not Root.middle.fset,Root.original is not Root.middle,Root.middle is not Root.current)
print("initial",x.cell,x.original,y.cell,x.route())
x.middle=5
print("old setter",x.cell,x.original,x.seen is x,y.cell)
x.cell=7
print("new setter",x.cell,x.middle,x.seen is x,y.cell)
try:
    x.original=4
except AttributeError:
    print("readonly",x.cell)
try:
    x.middle=x.problem
except ValueError as e:
    print("old error",e is x.problem,x.cell)
try:
    x.current=x.problem
except ValueError as e:
    print("new error",e is x.problem,x.cell)
