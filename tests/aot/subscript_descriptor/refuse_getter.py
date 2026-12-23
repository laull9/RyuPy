class CallableGetter:
    def __call__(self,descriptor,obj,owner):return lambda key:8
class Exotic:__get__=CallableGetter()
class Table:__getitem__=Exotic()
print(Table()[0])
