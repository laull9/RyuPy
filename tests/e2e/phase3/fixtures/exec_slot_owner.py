# 即使模块源码没有直接给 exec 赋值，外部对模块属性的写入仍必须可见。
def apply(make):
    return exec("token = 31", make())
