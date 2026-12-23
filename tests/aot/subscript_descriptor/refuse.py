class NeedsName:
    def __set_name__(self,owner,name):self.name=name
    def __get__(self,obj,owner):return lambda key:9
class Table:__getitem__=NeedsName()
print(Table()[0])
