# __module__ 来自实际执行 type() 的环境；显式元数据与失败之前旧绑定必须保留。
from fixtures import type_owner as owner
plain = owner.make("C0", {})
print(plain.__module__, plain.__qualname__)
explicit = owner.make("C1", {"__module__":"elsewhere", "__qualname__":"Outer.Inner"})
print(explicit.__module__, explicit.__qualname__)
qualified = owner.alias("C2", {"__qualname__":"Q2"})
print(qualified.__module__, qualified.__qualname__)
moduled = owner.alias("C3", {"__module__":"only_module"})
print(moduled.__module__, moduled.__qualname__)
print(owner.rebound().__module__)
caller = type("Current", (), {})
print(caller.__module__, caller.__qualname__)
target = "old"
box = {"__qualname__":42}
try:
    target = owner.make("Bad", box)
except TypeError as e:
    print(str(e))
print(target, box)
