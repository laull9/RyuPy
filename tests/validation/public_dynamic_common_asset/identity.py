# 无公开写入，实际动态直调，不依赖值缓存或整型装箱。
def leaf_identity(value):
    return value
def hot_identity(value):
    return leaf_identity(value)
print(hot_identity("identity"))
