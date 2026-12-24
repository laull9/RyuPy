from functools import cached_property
class Invalidator:
    def __set__(self, receiver, value):
        if value == "bad":
            raise ValueError("invalid")
        mapping = receiver.__dict__
        mapping["raw"] = value
        if "summary" in mapping:
            del mapping["summary"]

class Root:
    field = Invalidator()
    alias = field
    other = Invalidator()
    def __init__(self, initial=2):
        self.calls = 0
        self.field = initial
    @cached_property
    def summary(self):
        self.calls += 1
        return [self.raw, self.calls]
    def read(self):
        return self.summary

class Left(Root):
    def order(self): return "left"
class Right(Root):
    def order(self): return "right"
class Join(Left,Right): pass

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
