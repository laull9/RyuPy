# from 导入可取得正在初始化的对象，但失败不得靠父属性跳过下一次初始化。
import sys
import canopy

try:
    from canopy import branch
except RuntimeError:
    print("failed", hasattr(canopy, "branch"), "canopy.branch" in sys.modules)

from canopy import branch
print("ready", branch is canopy.branch, branch is sys.modules["canopy.branch"], canopy.calls)
canopy.branch = "shadow"
from canopy import branch as current
print("shadow", current, sys.modules["canopy.branch"] is branch)
