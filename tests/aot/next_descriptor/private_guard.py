"""zip_longest 独立私有消费合同仍不扩大其 descriptor 准入。"""
from itertools import zip_longest
class Step:
    def __get__(self,obj,owner):return obj.step
class Cursor:
    __next__=Step()
    def __iter__(self):return self
    def __init__(self):self.n=1
    def step(self):
        if self.n==0:raise StopIteration
        self.n-=1;return 7
print(list(zip_longest(Cursor(),[9,8])))
