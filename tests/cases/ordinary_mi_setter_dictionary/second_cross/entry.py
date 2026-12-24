from bank import Root,Invalidator
from leaf import Join,Leaf
x=Leaf(3)
y=Leaf(9)
held=Root.field
print("first",type(held) is Invalidator,Join.alias is held,x.summary,x.detail,y.summary,x.route())
saved=x.read
old=x.summary
x.alias=7
print("alias",saved(),x.__dict__["summary"] is x.summary,old is not x.summary,y.summary)
Root.field="ordinary"
x.field=11
print("ordinary",x.__dict__["field"],x.raw)
Root.field=held
x.field=12
print("restore",x.field,x.raw,x.summary,Root.field is held)
del x.__dict__["field"]
print("read after delete",x.field is held)
