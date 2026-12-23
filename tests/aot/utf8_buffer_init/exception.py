"""抛错和错误返回不撤销已观察到的状态，不隐式把用户专有参数转交给根。"""
import io
escaped=[]
class Late(io.TextIOWrapper):
    def __init__(self, buffer, verdict):
        escaped.append(self)
        self.label = verdict
        if verdict == "before": raise KeyError("before")
        super().__init__(buffer,encoding="utf-8")
        self.write(verdict)
        if verdict == "after": raise ValueError("after")
        return 17
for reason in ("before", "after", "invalid"):
    buf=io.BytesIO()
    try: Late(buf,reason)
    except (TypeError,KeyError,ValueError) as e: print(type(e).__name__,str(e))
    x=escaped[-1]
    print(type(x) is Late, x.label, x.buffer is buf, buf.closed)
    if x.buffer is not None:
        print(x.detach() is buf, buf.getvalue())
class Skip(io.TextIOWrapper):
    def __init__(self, marker): self.marker = marker
w=Skip(41)
print(w.marker,w.buffer is None)
try: w.close()
except ValueError as e: print(str(e))
b=io.BytesIO()
io.TextIOWrapper.__init__(w,b,encoding="utf-8")
print(w.detach() is b, w.marker)
