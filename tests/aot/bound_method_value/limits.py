"""单列据实拒绝的任意可调用 MethodType 构造；不能把普通函数路径误报为完整槽支持。"""
import types
events=[]
class Effect:
    def __call__(self, arg): return arg
    def __hash__(self): events.append("hash"); return 7
    def __eq__(self, other): events.append("eq"); return True
try: create=types.MethodType
except AttributeError: print("constructor absent",events)
else:
    obj=object()
    x=create(Effect(),obj)
    y=create(Effect(),obj)
    print("constructor",x()==obj,x==y,hash(x)==hash(y),events)
