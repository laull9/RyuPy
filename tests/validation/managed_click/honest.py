import io
import sys
root=io.TextIOWrapper
calls=[]
def resolve():
    calls.append('resolve')
    return root
class Meta(root):
    def __init__(self,raw):
        print("not called")
        super().__init__(raw)
class D(Meta):pass
class TextIOWrapper:
    def emit(self):return 'ordinary'
io.TextIOWrapper=TextIOWrapper
class Alias(io.TextIOWrapper):pass
print(Alias().emit(),D.__base__ is Meta,Meta.__base__ is root)
print(issubclass(Alias, root), isinstance(sys.stdout, Alias), type(sys.stdout) is root)
io.TextIOWrapper=root
print(io.TextIOWrapper is root,Meta.__mro__[1:] == root.__mro__)
