# 独立已登记父子模块：手工创建的规格不能污染真实模块的初始化、失败回滚与重试。
import sys
import pkg as p
from importlib.util import spec_from_loader
old = p.__spec__
made = spec_from_loader("pkg.child", None)
print("spec", made.parent, made.loader, made.origin, made.submodule_search_locations, made.has_location)
print("cold", p.__spec__ is old, "pkg.child" in sys.modules, hasattr(p, "child"))
try:
    import pkg.child
except ValueError as e:
    print("failure", str(e), len(p.log), hasattr(p, "child"), "pkg.child" in sys.modules)
import pkg.child
import pkg.child as again
print("hot", len(p.log), p.child is again, again is sys.modules["pkg.child"],
      p.log[0] is not p.log[1], again.__spec__ is p.log[1], again.__spec__ is not made)
