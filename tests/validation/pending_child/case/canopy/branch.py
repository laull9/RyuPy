# 两次真实初始化都要能拿到本次缓存对象，父包属性仅在成功之后才出现。
import sys
import canopy
from canopy import branch as pending

canopy.calls.append(pending is sys.modules["canopy.branch"])
print("pending", hasattr(canopy, "branch"))
if len(canopy.calls) == 1:
    raise RuntimeError("retry")
