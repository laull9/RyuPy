from contextlib import AbstractContextManager
Parent=AbstractContextManager.__base__
class Other:
    def value(self):
        return 31
class Child(Parent,Other):
    pass
x=Child()
print("child",x.value(),type(x) is Child,issubclass(Child,Parent),issubclass(Child,Other))
