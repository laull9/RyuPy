# 旧异常 property 读取本身不是实际 getter；捕获切不新增 descriptor 授权。
events=[]
class WithProperty(ValueError):
    @property
    def callback(self):
        events.append("getter")
        raise LookupError("getter failure")
e=WithProperty("x")
def arg():
    events.append("arg")
    return 7
try:
    e.callback(arg())
except Exception as err:
    print(type(err).__name__, events)
