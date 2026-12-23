# 参数遮蔽 globals 的普通回调，不应为字面上的同名调用改变模块执行域。
def invoke(globals):
    return globals()
