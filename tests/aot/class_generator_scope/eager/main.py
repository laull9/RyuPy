events=[]
Eager="old"
def make(i,seen):
    events.append((i,seen))
    return (i,seen)
class Eager:
    Eager="class shadow"
    source=(1,2)
    items=(*tuple(make(i,Eager) for i in source if i>0),make(3,Eager))
print(Eager.items)
print(events)
