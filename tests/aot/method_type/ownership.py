"""显式绑定不执行目标的描述符；捕获的底层身份优先于伪造字段。"""
import types
events=[]
class Both:
    def __get__(self,obj,cls): events.append("getter"); raise ValueError("unexpected getter")
    def __call__(self,obj,number): return obj.tag+number
class Owner: pass
class method: pass
def bundle(left,right,n): return left.tag,right.tag,n
def markers(obj): return obj.tag
def exercise(make):
    t=Both();a=Owner();b=Owner();a.tag=3;b.tag=7
    print("impostor",isinstance(method(),make))
    markers.__self__=t
    markers.__func__=t
    factory=make(make,markers)
    print("self-constructor",factory(a)(),factory(a).__func__ is markers)
    captures=make(markers,markers)
    print("self-is-target",captures.__func__ is captures.__self__)
    saved=make(markers,a)
    print("auth",saved.__self__ is a,saved.__func__ is markers,saved())
    cb=make(t,b);Owner.member=cb
    print("descriptor",a.member is cb,cb(2),events)
    deep=make(make(bundle,a),b)
    print("stack",deep(9),deep.__self__ is b,deep.__func__.__self__ is a)
    for name in ("__self__","__func__"):
        try: setattr(cb,name,a)
        except AttributeError as exc: print("readonly",name,str(exc))
    Owner.member=make(t,a)
    print("replace",cb(0),b.member(0),cb.__self__ is b,events)
try: bind=types.MethodType
except AttributeError: print("method constructor absent")
else: exercise(bind)
