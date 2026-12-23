"""两个描述符必须分别取值；捕获 exit 后 enter 的类重绑只作用于后续 with。"""
events=[]
class Getter:
    def __init__(self,name): self.name=name
    def __get__(self,obj,cls):
        events.append(("get",self.name))
        if self.name=="exit":
            def leave(*args): events.append("old exit")
            return leave
        def enter():
            events.append("enter")
            cls.__exit__=new_exit
            return obj
        return enter
def new_exit(self,*args):
    events.append(("new exit",self is r))
class Resource:
    __enter__=Getter("enter")
    __exit__=Getter("exit")
r=Resource()
with r: events.append("body1")
with r: events.append("body2")
print(events)
# 类上 getter 真重绑，不执行 descriptor 实例字段或过期缓存。
def another_get(self,obj,cls):
    events.append(("new get",self.name,cls is Resource))
    return lambda: obj
Getter.__get__=another_get
events.clear()
with r as value: events.append(value is r)
print(events)
