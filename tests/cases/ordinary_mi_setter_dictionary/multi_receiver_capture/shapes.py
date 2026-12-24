from functools import cached_property
class Reset:
    def __set__(self, receiver, value):
        mapping=receiver.__dict__
        mapping["raw"]=value
        for key in ("first","second"):
            if key in mapping:
                del mapping[key]
class Root:
    field=Reset()
    alias=field
    def __init__(self,value=2):
        self.field=value
    @cached_property
    def first(self): return self.raw+1
class Left(Root):
    extra=Reset()
    extra_alias=extra
    @cached_property
    def second(self): return self.raw+10
class Right(Root): pass
class Join(Left,Right): pass
