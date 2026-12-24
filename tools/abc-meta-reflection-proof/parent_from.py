from abc import ABC as Parent, ABCMeta
from contextlib import AbstractContextManager
print("same", Parent is AbstractContextManager.__base__,type(Parent) is ABCMeta)
p=Parent()
print("root",type(p) is Parent)
class Child(Parent):
    def value(self):
        return 17
x=Child()
x.extra=3
print("child",x.value(),x.extra,type(x) is Child,type(Child) is ABCMeta,Child.__base__ is Parent)
