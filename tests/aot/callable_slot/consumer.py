"""原版 SortedDict 用 callable 区分键函数与输入；误判会悄悄丢掉所有记录。"""
from sortedcontainers import SortedDict
from functools import partial
class Pairs:
    def __iter__(self): return iter([(2,'b'), (1,'a')])
class Transform:
    def __call__(self, value): return -value
def sample(source):
    result=SortedDict(source)
    print("records",len(result),list(result.items()),result.key is None)
def registration(source):
    try: partial(source)
    except TypeError as err: return str(err)
    return "accepted"
pairs=Pairs()
print("callable", callable(pairs), registration(pairs))
sample(pairs)
pairs.__call__=len
print("shadow", callable(pairs), registration(pairs))
sample(pairs)
reverse=Transform()
r=SortedDict(reverse, {1:'a',2:'b'})
print("real callback",list(r.items()),r.key is reverse,registration(reverse))
