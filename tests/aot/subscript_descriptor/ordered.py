"""真实有序用户容器，标准 bisect 按普通下标协议选择中点并插入。"""
from bisect import bisect_left,bisect_right,insort_right
events=[]
class Getter:
    def __get__(self,obj,cls):
        events.append(("get",obj.__class__ is cls))
        return obj.fetch
class Store:
    __getitem__=Getter()
    def __init__(self,values):self.values=values
    def __len__(self):return len(self.values)
    def fetch(self,key):events.append(("item",key));return self.values[key]
    def insert(self,key,value):events.append(("insert",key,value));self.values.insert(key,value)
class Child(Store):pass
s=Child([2,4,6,8])
s.__getitem__=None
print(s[1],s[3],bisect_left(s,5),bisect_right(s,6))
insort_right(s,5)
print(s.values,events)
