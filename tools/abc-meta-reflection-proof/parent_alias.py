from contextlib import AbstractContextManager
Parent=AbstractContextManager.__base__
print("parent",Parent.__module__,Parent.__name__,Parent.__base__ is object)
p=Parent()
print("root",type(p) is Parent)
try:
    p.x=1
except AttributeError:
    print("root slots")
class Child(Parent):
    def value(self):
        return 17
x=Child()
x.extra=3
print("child",x.value(),x.extra,type(x) is Child,issubclass(Child,Parent),Child.__base__ is Parent)
