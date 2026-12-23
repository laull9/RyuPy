# 暂存正在初始化的规格；第一次故意失败。
import pkg
import sys
pkg.log.append(__spec__)
print("inside", __name__, __package__, __spec__.name, __spec__.parent,
      sys.modules[__name__].__dict__ is globals(), hasattr(pkg, "child"))
if len(pkg.log) == 1:
    raise ValueError("sentinel")
