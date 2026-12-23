"""显式切：声明超类来自函数定义，接收者只能由实际实参决定。"""
import types
class Root:
    def mark(self): return "root",self.key
class Middle(Root):
    def mark(self): return "middle",self.key
    def cause(self): return super().mark()
class Child(Middle):
    def mark(self): return "child",self.key
class Stranger:
    def mark(self): return "stranger",self.key
def examine(f):
    try: return f()
    except (RuntimeError,TypeError) as e: return type(e).__name__,str(e)
try: make=types.MethodType
except AttributeError: print("method constructor absent")
else:
    a=Child();a.key="C";b=Stranger();b.key="S"
    print(examine(make(Middle.cause,a)),examine(make(Middle.cause,b)))
class Boundary:
    def mark(self): return "boundary",self.key
class Outer(Boundary):
    def run(self, callback, touch):
        if touch: return super().mark()
        return callback()
if hasattr(types,"MethodType"):
    h=Outer();h.key="H"
    out=types.MethodType(Middle.cause,a)
    print("outer",h.run(out,True))
    try: print("inside",h.run(out,False))
    except (RuntimeError,TypeError) as exc: print("inside",type(exc).__name__,str(exc))
def indirect(receiver):
    return Middle.cause(receiver)
if hasattr(types,"MethodType"):
    through=types.MethodType(indirect,a)
    try: print("indirect",h.run(through,False))
    except (RuntimeError,TypeError) as exc: print("indirect",type(exc).__name__,str(exc))
