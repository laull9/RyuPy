"""getter 与下标调用错误各自保身份，不重试、不替换原键。"""
events=[]
marker=ValueError("getter")
missing=KeyError("key")
class Slot:
    def __get__(self,obj,cls):
        events.append("get")
        if mode=="lookup":raise marker
        if mode=="noncall":return 17
        return obj.fetch
class Table:
    __getitem__=Slot()
    def fetch(self,key):
        events.append(("fetch",key))
        if mode=="item":raise missing
        return key+1
t=Table()
for mode in ("lookup","item","noncall","ok"):
    events.clear()
    try:value=t[5]
    except ValueError as exc:print(mode,exc is marker,events)
    except KeyError as exc:print(mode,exc is missing,events)
    except TypeError as exc:print(mode,type(exc).__name__,events)
    else:print(mode,value,events)
# 实例上的 __getitem__ 不是 Python 下标协议。
class Fake:pass
f=Fake()
f.__getitem__=lambda key:99
try:f[1]
except TypeError as err:print(str(err))
