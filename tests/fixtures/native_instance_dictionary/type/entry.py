Record=type("Record", (), {})
obj=Record()
obj.a=7
d=obj.__dict__
print("existing",d is obj.__dict__,dict(d))
d["a"]=9
print("live",obj.a)
