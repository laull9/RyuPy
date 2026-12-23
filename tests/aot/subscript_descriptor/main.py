"""真实下标对象原样到达已绑定回调；getter owner 取当前真实类。"""
events=[]
token=object()
class Worker:
    def item(self,key):
        if key is token:
            events.append(("token",self is worker,key is token))
            return 101
        if isinstance(key,slice):
            events.append(("slice",key.start,key.stop,key.step))
            return 202
        events.append(("index",self is worker,key))
        return key*10
worker=Worker()
class Slot:
    def __get__(self,obj,cls):
        events.append(("getter",isinstance(self,DerivedSlot),obj.__class__ is cls))
        return worker.item
class DerivedSlot(Slot):pass
class Table:
    __getitem__=DerivedSlot()
class Child(Table):pass
t=Child()
t.__getitem__=123
print(t[token],t[3],t[1:8:2],t[-1])
print(events)
