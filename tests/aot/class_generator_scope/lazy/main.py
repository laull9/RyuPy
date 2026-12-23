events=[]
factor=10
limit=10
class Cursor:
    def __iter__(self):
        events.append("iter")
        return iter((1,2,3))
def report(i,value):
    events.append(("yield",i,value))
    return i+value
class Owner:
    source=Cursor()
    factor=999
    limit=0
    i=777
    before=tuple(events)
    g=(report(i,factor) for i in source if i<limit)
    created=tuple(events)
print(Owner.before,Owner.created,events,Owner.i)
factor=100
limit=3
print(next(Owner.g),next(Owner.g),next(Owner.g,"done"))
print(events,Owner.i)
class Mystery:
    secret_only=9
    g=(secret_only+x for x in (1,))
print("unconsumed")
try:
    next(Mystery.g)
except NameError:
    print("not class closure")
