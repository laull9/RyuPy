# ryupy: pending
# 名称后续切成普通类时，先前的直接调用仍应使用当时的导入绑定，独立于 tee 缓冲语义。
from itertools import starmap

print(list(starmap(len, [([2, 3],)])))

class starmap:
    pass

print(type(starmap()) is starmap)
