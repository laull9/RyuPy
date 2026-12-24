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
