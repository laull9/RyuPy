"""indexed-only 迭代 fallback 仍非本候选，不改变 iter 的现有边界。"""
class Slot:
    def __get__(self,obj,owner):return obj.item
class Table:
    __getitem__=Slot()
    def item(self,key):
        if key>1:raise IndexError
        return key+10
print(next(iter(Table())))
