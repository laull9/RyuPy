"""仍尊重 zip_longest 的私有 indexed-only descriptor 拒绝。"""
from itertools import zip_longest
class Slot:
    def __get__(self,obj,owner):return obj.item
class Table:
    __getitem__=Slot()
    def item(self,key):
        if key>1:raise IndexError
        return key+10
print(list(zip_longest(Table(),[1,2,3])))
