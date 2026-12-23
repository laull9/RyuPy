"""实际整数值与方法元数据均保留对象身份；相等数值不等于同一接收者。"""
from types import MethodType
calls=[]
class Meter(int):
    def read(self, amount):
        calls.append(self)
        return self+amount
class Counter(int):
    def scale(self, factor):
        return int(self)*factor
left=Meter(12)
same=Meter(12)
m=left.read
n=left.read
other=same.read
print(m.__self__ is left,m.__func__ is Meter.read,type(m) is MethodType)
print(m is not n,m==n,other!=m,hash(m)==hash(n),len({m,n,other}))
print(m(3),calls[-1] is left,other(4),calls[-1] is same)
rebound=MethodType(Meter.read,same)
print(rebound==other,rebound.__self__ is same,rebound.__func__ is m.__func__,rebound(7))
c=Counter(9)
print(c.scale.__self__ is c,c.scale.__func__ is Counter.scale,c.scale(4))
cache={m:23,other:29}
print(cache[n],cache[rebound],len(cache))
