events=[]
class Step:
    def __get__(self,obj,owner):
        events.append(("get",owner.__name__,obj.__class__ is owner))
        return obj.advance
class Cursor:
    __next__=Step()
    def __init__(self,n):self.n=n
    def __iter__(self):events.append("iter");return self
    def advance(self):
        if self.n==0:raise StopIteration("done")
        events.append(("next",self.n));self.n-=1;return self.n
class Child(Cursor):pass
v=Child(3);v.__next__=0
print(iter(v) is v,next(v))
for x in v:print(x)
print(next(v,"end"),events)
events.clear()
print(list(Cursor(2)),events)
events.clear()
print(tuple(Cursor(2)),events)
events.clear()
print(list(enumerate(Cursor(2))),events)
