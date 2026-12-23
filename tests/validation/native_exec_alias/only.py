# 没有 exec 调用点/源码正文的程序也能读并传递真实对象；不能把它和执行资格混淆。
from __future__ import absolute_import
def hold(value):
    return value
print(hold(exec) is exec)
