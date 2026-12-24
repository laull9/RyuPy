class Root:
    def __init__(self, initial=2):
        self.raw=initial
    @property
    def value(self):
        "getter"
        return self.raw
    previous=value
    @value.setter
    def value(self, supplied):
        self.raw=supplied
    current=value

class Left(Root):
    def order(self): return "left"
class Right(Root):
    def order(self): return "right"
class Join(Left,Right): pass

a=Join()
b=Join(9)
print("descriptors",Root.previous is not Root.value,Root.current is Root.value,Join.value is Root.value,Root.previous.fset is None,Root.value.fget is Root.previous.fget,Root.value.fset is not None)
print("before",a.value,a.previous,b.value)
a.value=7
print("after",a.previous,a.current,b.value)
try:
    a.previous=3
except AttributeError:
    print("old alias readonly",a.value)
