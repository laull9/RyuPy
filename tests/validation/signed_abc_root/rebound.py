from abc import ABCMeta
events=[]
def alternate(name,bases,ns):
    events.append(("alternate",name,bases))
    return ns["x"]
Alias=ABCMeta
Alias=alternate
def read():
    print("body")
    return 27
class Root(metaclass=Alias):
    x=read()
print(events,Root)
