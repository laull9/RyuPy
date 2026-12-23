# 真普通实例模块失败后旧定义逃逸；第二代返回公开同名但实际不同 module。
import history
import builtins as native
import fake
selected=native if history.fail else fake
def fetch():
    return selected
history.held.append(fetch)
if history.fail:
    raise ValueError("first import")
