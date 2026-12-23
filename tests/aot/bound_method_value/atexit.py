"""标准库回调撤销接收重新绑定的方法；不能残留被注销的回调。"""
import atexit
events=[]
class Sink:
    def __init__(self, name): self.name=name
    def push(self, value): events.append((self.name,value))
a=Sink("alpha")
b=Sink("beta")
atexit.register(a.push,1)
atexit.register(b.push,2)
atexit.register(a.push,3)
atexit.unregister(a.push)
atexit.register(b.push,4)
atexit._run_exitfuncs()
print(events)
