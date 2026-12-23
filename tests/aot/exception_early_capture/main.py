# 固定通用异常对象方法属性预捕获；不依赖 add_note。
events=[]
class Signal(RuntimeError):
    def fire(self, value):
        events.append(('old', self.args[0], value))
        return 'old'
def new(self, value):
    events.append(('new',self.args[0],value))
    return 'new'
first=Signal("first")
second=Signal("second")
current=first
def rebind():
    global current
    Signal.fire=new
    current=second
    events.append("arg")
    return 7
print(current.fire(rebind()),events)
events.clear()
print(current.fire(8),events)
events.clear()
def old_callback(x):
    events.append(("old cb",x))
def new_callback(x):
    events.append(("new cb",x))
first.callback=old_callback
def rebind_instance():
    first.callback=new_callback
    events.append("arg")
    return "x"
first.callback(rebind_instance())
print(events)
events.clear()
def loud():
    events.append("unexpected")
    raise RuntimeError("wrong")
try:
    first.missing(loud())
except Exception as e:
    print(type(e).__name__,events)
