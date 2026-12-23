class Base:
    def value(self):
        return 3
class Child(Base):
    def value(self):
        return super().value()+5
f=Child.value
print("ordinary",Child().value())
try:
    wrapper=f.__get__
    print("nonbinding",wrapper(None,Child) is f)
    bound=wrapper(Child())
    print("bound",bound())
except NotImplementedError:
    print("lexical-refused")
