# 两个真实源码模块的字典不能混淆；删除、重绑和回调均须按调用时状态执行。
import registry
from helper import state
import shadow

d = registry.namespace()
print(d is registry.namespace(), d is state.snapshot(), state.get("value"))
d["value"] = 9
print(registry.current(), registry.value, state.get("value"))
registry.write(11)
print(d["value"])
del d["value"]
try:
    registry.current()
except NameError:
    print("unbound")
registry.write(13)
print(d["value"], registry.current())

def replacement():
    return 17

d["globals"] = replacement
print(registry.namespace(), shadow.invoke(replacement))
del d["globals"]
print(d is registry.namespace())
