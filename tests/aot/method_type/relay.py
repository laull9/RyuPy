"""独立事件总线：带副作用 callable 与接收者身份，绑定不预先执行。"""
import types
events=[]
class Target:
    def __hash__(self): events.append("target hash"); return 12
    def __eq__(self,other): events.append("target eq"); return True
    def __call__(self, receiver, value=None):
        events.append(receiver.name)
        if value=="fail": raise ValueError("rejected")
        return receiver.name,value
class Listener:
    def __hash__(self): raise ValueError("receiver hash")
    def __eq__(self,other): raise ValueError("receiver eq")
def exercise(bind):
    u=Listener();u.name="red"
    v=Listener();v.name="blue"
    f,g=Target(),Target()
    left=bind(f,u); right=bind(g,u); other=bind(g,v)
    print("born",events,left.__self__ is u,left.__func__ is f)
    print("equal",left==right,left==other,events)
    print("hash",hash(left)==hash(right),events)
    for call in (left,other):
        try: print("sent",call(value="ok"),call.__self__.name)
        except ValueError as e: print("unexpected",str(e))
    try: left("fail")
    except ValueError as e: print("error",str(e),events)
try: maker=types.MethodType
except AttributeError: print("method constructor absent")
else: exercise(maker)
