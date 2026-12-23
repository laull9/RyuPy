"""绑定存活跨实例字段遮蔽，用户函数正常修改，错误对象保持原身份。"""
from types import MethodType
events=[]
marker=ValueError("kept")
class Flag(int):
    def test(self, value=None):
        events.append(self)
        if value is None: raise marker
        return value
x=Flag(17)
saved=x.test
print(saved.__self__ is x,saved.__func__ is Flag.test,callable(saved))
def replacement(val): return val+2
x.test=replacement
print(x.test is replacement,x.test(4),saved(9),events[-1] is x)
del x.test
print(x.test==saved,hash(x.test)==hash(saved))
for key in ("__self__","__func__"):
    try: setattr(saved,key,None)
    except AttributeError as exc: print(str(exc))
    try: delattr(saved,key)
    except AttributeError as exc: print(str(exc))
try: saved()
except ValueError as exc: print(exc is marker,events[-1] is x)
d=MethodType(Flag.test,x)
print(d==saved,d(11),type(x+2) is int,type(x) is Flag)
