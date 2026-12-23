"""保留默认及普通 property、普通 tuple 存储与 collections.namedtuple 的边界。"""
from typing import NamedTuple
from collections import namedtuple
class Ordinary(NamedTuple):
    n:int
    @property
    def triple(self): return self.n*3
    def bigger(self,old): return self.n>old
v=Ordinary(2)
print(v.triple,v.bigger(1),tuple(v),repr(v),str(v))
Plain=namedtuple("Plain","a")
print(str(Plain(3)),repr(Plain(3)))
