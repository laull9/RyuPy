from operator import attrgetter
events=[]
marker=LookupError("accessor marker")
class Details(ValueError):
    @property
    def status(self):
        events.append(("get",self is first or self is second))
        return self.payload
    @status.setter
    def status(self,value):
        events.append(("set",self is first or self is second,value))
        self.payload=value
    @status.deleter
    def status(self):
        events.append(("del",self is first or self is second))
        self.payload="deleted"
class More(Details):
    pass
first=Details("one")
second=More("two")
first.payload=1
second.payload=2
print(Details.status is More.status)
print(first.status,attrgetter("status")(second),getattr(second,"status"))
first.status=5
setattr(second,"status",7)
print(first.status,second.status)
del first.status
delattr(second,"status")
print(first.status,second.status)
print(events)
print(first.args,second.args,first.__class__ is Details,second.__class__ is More)
