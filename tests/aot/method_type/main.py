"""任意普通接收者、真实元数据、嵌套绑定、异常顺序与等价键。"""
import sys
import types
class Token:
    def combine(self, receiver, value): return self.code, receiver.code, value
class Record:
    def tag(self, value): return self.code + value
def join(receiver, value="!"): return receiver.code + value
def describe(f, *args, **kwargs):
    try: return f(*args, **kwargs)
    except (TypeError, ValueError, AttributeError) as exc: return type(exc).__name__, str(exc)
def exercise(m):
    t=Token(); t.code="T"
    r=Record(); r.code="R"
    callback=m(join,r)
    print("plain",callback(),callback(value="?"),callback.__func__ is join,callback.__self__ is r,callable(callback),type(callback) is m,isinstance(callback,m))
    print("cross",m(Record.tag,t)("x"),m(len,[2,3])())
    previous=t.combine
    nested=m(previous,r)
    print("nested",nested(8),nested.__func__ is previous,nested.__self__ is r)
    a=m(Record.tag,r); b=r.tag
    print("key",a==b,b==a,hash(a)==hash(b),len({a,b}),{b:9}[a])
    print("fresh",a is m(Record.tag,r),m(join,t)==callback,callback.__name__)
    Token.stored=callback
    print("stored",t.stored is callback,Token.stored is callback,t.stored("!"))
    for args in [(),(1,),(1,2,3),(1,None)]:
        print("bad",describe(m,*args))
    print("bad-keyword",describe(m,function=join,instance=r))
    e=describe(m,join,None)
    expected="self must not be None" if sys.version_info[1]==9 else "instance must not be None"
    print("none",e[0],e[1]==expected)
try: maker=types.MethodType
except AttributeError: print("method constructor absent")
else: exercise(maker)
