"""先由 Python 求值 receiver/key，之后 getter；返回 callable 不可被二次绑定/重取。"""
events=[]
class Slot:
    def __get__(self,obj,owner):
        events.append(("getter",owner.__name__))
        owner.__getitem__=new_method
        def captured(key):
            events.append(("captured",obj is table,key))
            return key+1
        return captured
def new_method(self,key):
    events.append(("new method",self is table,key))
    return key+2
class Table:__getitem__=Slot()
table=Table()
def target():events.append("target");return table
def key():events.append("key");return 9
print(target()[key()])
print(target()[key()])
print(events)
# 真 getter 的类型重绑在下一次重新读取，不能借用过期 callback。
class Independent:
    __getitem__=Slot()
i=Independent()
def other(self,obj,owner):
    events.append(("new getter",owner is Independent))
    return lambda k:k*3
Slot.__get__=other
events.clear()
print(i[7],events)
