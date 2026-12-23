# 普通独立根类组：固定 C3 次序、接收者和基类属性变更后的下一次调用。
class Prefix:
    def emit(self):
        return "p/" + super().emit()

class Middle:
    def emit(self):
        return "m/" + super().emit()

class End:
    def emit(self):
        return "end"

class All(Prefix, Middle, End):
    pass

class Pair(Middle, End):
    pass

class Swap(Middle, Prefix, End):
    pass

print(All.__bases__ == (Prefix, Middle, End))
print(All.__mro__ == (All, Prefix, Middle, End, object))
print(All().emit(), Pair().emit(), Swap().emit())
print(issubclass(All, End), isinstance(Pair(), Prefix))
def changed(self):
    return "new"
End.emit = changed
print(All().emit(), Pair().emit(), Swap().emit())
