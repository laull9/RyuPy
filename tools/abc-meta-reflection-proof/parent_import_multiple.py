from abc import ABC
class Other:
    def value(self):
        return 31
class Child(ABC,Other):
    pass
x=Child()
print("child",x.value(),type(x) is Child,issubclass(Child,ABC),issubclass(Child,Other))
