"""可复用事件队列客户：使用未改标准 bisect API，真实派生数值保存 ID。"""
from bisect import bisect_left,insort
class Priority(int): pass
rank=[]
for i in range(2048):
    p=Priority((i*631)%4099-2048)
    p.ident=i
    insort(rank,p)
bound=bisect_left(rank,Priority(99))
first,last_id=rank[0].ident,rank[-1].ident
saved=rank[:]
digest=0
last=-10000
for i in range(2048):
    x=rank.pop(0)
    if type(x) is not Priority or x is not saved[i] or x<last:
        raise AssertionError("wrong object/order")
    last=x
    digest+=x.ident*int(x)
print(digest,len(rank),bound,first,last_id)
