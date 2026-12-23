# 声明时只构造名称序列；入口可在两次真实 import 之间修改它。
alpha = 17
_private = 31
omega = 99
__all__ = ["_private"] + ["missing", "omega"]
def marker():
    return "source"
