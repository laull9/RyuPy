# 不同布局及参数名称：直接调用可作为表达式的一部分。
value = 31

def get(key):
    return globals()[key]

def snapshot():
    return globals()
