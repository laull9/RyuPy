# 从工具模块发起动态类型创建，调用者的 globals 必须与入口模块分开。
def make(name, namespace):
    return type(name, (), namespace)
def alias(name, namespace):
    factory = type
    return factory(name, (object,), namespace)
def rebound():
    global __name__
    old = __name__
    __name__ = "edited"
    try:
        return type("Changed", (), {})
    finally:
        __name__ = old
