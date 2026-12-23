"""每次推进按真实 descriptor 类及当前 cursor 类查找，不缓存 getter 或重新绑定返回值。"""
events=[]
class Worker:
    def __init__(self):self.n=10
    def step(self):
        events.append(("worker",self is worker))
        self.n+=1;return self.n
worker=Worker()
class Getter:
    def __get__(self,obj,cls):
        events.append(("getter",cls.__name__,obj is x))
        return worker.step
class DerivedGetter(Getter):pass
class Cursor:
    __next__=DerivedGetter()
    def __iter__(self):return self
class Derived(Cursor):pass
x=Derived()
cursor=iter(x)
print(next(cursor),next(cursor),cursor is x)
def another(self,obj,cls):
    events.append(("new getter",isinstance(self,DerivedGetter),cls is Derived))
    return lambda:29
Getter.__get__=another
print(next(cursor))
def ordinary(self):
    events.append(("ordinary",self is x))
    return 44
Cursor.__next__=ordinary
print(next(cursor),events)
