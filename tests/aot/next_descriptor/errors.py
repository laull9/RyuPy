"""只有真的 __next__ 槽；getter 失败、调用失败、StopIteration/default 精确区分。"""
events=[]
stop=StopIteration("kept")
failure=ValueError("getter")
class Step:
    def __get__(self,receiver,owner):
        events.append(("getter",receiver.__class__ is owner))
        if mode=="lookup-error":raise failure
        if mode=="lookup-stop":raise stop
        if mode=="noncall":return 17
        return receiver.step
class Cursor:
    __next__=Step()
    def __iter__(self):return self
    def step(self):
        events.append("call")
        if mode=="call-error":raise failure
        if mode=="call-stop":raise stop
        return 31
x=Cursor();fallback=object()
for mode in ("lookup-error","lookup-stop","call-error","call-stop","noncall","ok"):
    events.clear()
    try: print(mode,next(x))
    except ValueError as err:print(mode,err is failure,events)
    except StopIteration as err:print(mode,err is stop,err.value,events)
    except TypeError as err:print(mode,type(err).__name__,events)
    events.clear()
    try: result=next(x,fallback)
    except ValueError as err:print("fallback",err is failure,events)
    except TypeError as err:print("fallback",type(err).__name__,events)
    else: print("fallback",result is fallback,events)
# 用户本身不是永久耗尽的 native 游标；下一次 getter 仍观察当前状态。
mode="call-stop"
print(list(x))
mode="ok"
print(next(x))
