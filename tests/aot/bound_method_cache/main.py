# 预先绑定到应用服务的回调不应在命中调用缓存时改绑到中继对象。
class Worker:
    def __init__(self, label):
        self.label = label
    def emit(self, number=0):
        return self.label, number

class Endpoint:
    def __init__(self, label):
        self.label = label

server = Worker("server")
a = Endpoint("a")
b = Endpoint("b")
Endpoint.emit = server.emit

def call_fixed(obj):
    return obj.emit(7)
def call_kw(obj):
    return obj.emit(number=8)

print([call_fixed(x) for x in (a, b, a, b)])
print([call_kw(x) for x in (a, b, a, b)])

# 已逃逸的回调不随宿主的重绑改变；类方法的普通命中仍绑定实际子类。
saved = a.emit
backup = Worker("backup")
Endpoint.emit = backup.emit
print("replaced", [call_fixed(x) for x in (a, b, a)], saved(7))
Endpoint.emit = Worker.emit
print("ordinary", [call_fixed(x) for x in (a, b, a)])
a.emit = server.emit
print("shadow", [call_fixed(x) for x in (a, b, a, b)])
del a.emit
print("restored", [call_fixed(x) for x in (a, b)])

events = []
class Switch:
    def __init__(self, label):
        self.label = label
        self.steps = 0
    def original(self):
        return self.label
    @property
    def task(self):
        self.steps += 1
        events.append(self.steps)
        if self.steps == 2:
            raise ValueError("getter")
        if self.steps == 1:
            return self.original
        return server.emit

def dispatch(x):
    try:
        return x.task()
    except ValueError as exc:
        return str(exc)
x, y = Switch("x"), Switch("y")
print("property", [dispatch(o) for o in (x, x, x, y, y, y)], events)

class Routing:
    def __init__(self, label): self.label = label
    def __getattr__(self, name):
        events.append(name)
        return backup.emit
def missing(x):
    return x.late(11)
print("fallback", [missing(o) for o in (Routing("first"), Routing("second"), Routing("third"))], events[-3:])

class Group:
    @classmethod
    def code(cls): return cls.__name__
class Team(Group): pass
def key(x): return x.code()
print("class", [key(i) for i in (Group(), Team(), Team(), Group())])
