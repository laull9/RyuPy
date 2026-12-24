from contextlib import AbstractContextManager
class Child(AbstractContextManager.__base__):
    def value(self):
        return 23
x=Child()
print("child",x.value(),type(x) is Child,Child.__base__ is AbstractContextManager.__base__)
