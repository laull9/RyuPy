"""默认普通类不取得任何整数布局授权；方法复用已有普通协议。"""
from types import MethodType
class Ordinary:
    def read(self,value): return value+1
x=Ordinary()
m=x.read
print(m.__self__ is x,m.__func__ is Ordinary.read,type(m) is MethodType)
print(m==x.read,m(12),3+9,15>8,-7)
