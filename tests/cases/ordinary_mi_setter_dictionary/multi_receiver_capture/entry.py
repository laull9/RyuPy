import shapes
from shapes import Root,Left,Join
from alternate import Reset as Replacement
old=shapes.Reset
field=Root.field
extra=Left.extra
x=Join()
dictionary=x.__dict__
print("receivers",type(field) is old,type(extra) is old,field is not extra,Root.alias is field,Left.extra_alias is extra)
print("initial",x.first,x.second,dictionary["first"],dictionary["second"])
shapes.Reset=Replacement
print("rebound",shapes.Reset is Replacement,old is not Replacement,Root.field is field,Left.extra is extra)
x.extra_alias=5
print("invalidated","first" not in dictionary,"second" not in dictionary,x.first,x.second)
x.alias=7
print("old captured",type(x.field) is old,type(x.extra) is old,x.first,x.second,x.__dict__ is dictionary)
