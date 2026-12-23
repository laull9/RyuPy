"""用于事件订阅、哈希表与去重：重新读取方法必须命中原键，不执行 receiver 的值协议。"""
calls=[]
class Listener:
    def __init__(self, label): self.label=label
    def task(self): return self.label
    other=task
    def __eq__(self, value): calls.append("eq"); return True
    def __hash__(self): calls.append("hash"); raise ValueError("receiver hash")
class Child(Listener): pass
one=Child("A")
two=Child("B")
saved=one.task
print("pair",saved is one.task,saved==one.task,saved!=one.task,saved==one.other,saved==two.task)
print("hash",hash(saved)==hash(one.task),hash(saved)==(object.__hash__(one)^hash(saved.__func__)),calls)
d={saved:"first"}
d[one.task]="changed"
d[two.task]="second"
print("mapping",len(d),d.get(one.other),d.get(two.task),list(d.values()),calls)
s={saved,one.other,two.task}
print("set",len(s),one.task in s,two.other in s,calls)
def changed(self): return "new"
Listener.task=changed
print("replace",saved==one.task,saved==one.other,one.task in d,one.other in d,saved(),one.task(),calls)
class Other:
    __hash__=None
    def send(self): return 13
    @classmethod
    def controller(cls): return cls
    @staticmethod
    def plain(): return 14
class Plugin(Other): pass
o=Plugin()
print("unhashable",hash(o.send)==hash(o.send),o.send in {o.send},o.send==o.send)
print("classmethod",Other.controller==Plugin.controller,Plugin.controller==o.controller,hash(Plugin.controller)==hash(o.controller))
print("static",o.plain is Other.plain, o.plain in {Other.plain},o.send==Other.plain)
class Reverse:
    def __eq__(self, other): calls.append("reverse");return True
print("mixed",o.send==Reverse(),calls)
try: print(o.send<o.send)
except TypeError as e: print(str(e))
