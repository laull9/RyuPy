from shapes import Root,Left,Right,Join

a=Join()
b=Join(9)
first=a.summary
saved=a.read
mapping=a.__dict__
print("descriptor",Root.field is Root.alias,Root.field is not Root.other,Join.alias is Root.field,a.field is Root.field)
print("cache",first,saved() is first, mapping["summary"] is first,b.summary,b.__dict__ is not mapping)
a.alias=5
print("invalidated","summary" not in mapping,mapping["raw"],saved(),a.calls)
try:
    a.field="bad"
except ValueError as e:
    print("error",str(e),mapping["raw"],saved(),a.calls)
mapping["raw"]=44
print("direct",a.summary,mapping["raw"])
del a.summary
print("recreated",saved(),mapping["summary"] is a.summary)
a.other=7
print("other","summary" not in mapping,a.summary,b.summary)
