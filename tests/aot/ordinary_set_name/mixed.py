# 有真实 cached_property 的布局与用户命名 hook 不能夹在两个终结阶段交错。
from functools import cached_property
events=[]
class Descriptor:
    def __set_name__(self,owner,name):
        events.append(name)
class Owner:
    value=Descriptor()
    @cached_property
    def number(self):
        return 4
print(events,Owner().number)
