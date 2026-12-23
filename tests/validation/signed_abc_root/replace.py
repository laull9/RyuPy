from abc import ABCMeta
events=[]
class Old:
    pass
Root=Old
def replace(f):
    events.append(("decorator",Root is Old,type(f) is ABCMeta))
    return f
def read():
    events.append(("body",Root is Old))
    return 1
@replace
class Root(metaclass=ABCMeta):
    x=read()
print(events,Root is Old,Root.x)
