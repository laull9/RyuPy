# CP type_new 快照当前 own 命名空间；每个对象的实际类钩子再次查取。
events=[]
class Recorder:
    def __init__(self,label):
        self.label=label
    def __set_name__(self,owner,name):
        events.append(("old",self.label,name))
        if name=="first":
            owner.second=replacement
            del owner.third
            owner.extra=added
            Recorder.__set_name__=later

def later(self,owner,name):
    events.append(("new",self.label,name))
first=Recorder("first")
second=Recorder("second")
third=Recorder("third")
replacement=Recorder("replacement")
added=Recorder("added")
class Owner:
    first=first
    second=second
    third=third
print(events)
print(Owner.first is first, Owner.second is replacement, hasattr(Owner,"third"), getattr(Owner,"extra",None) is added)
