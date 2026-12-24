from builtins import property as accessor

class Root:
    def __init__(self, raw=2):
        self.raw=raw
        self.problem=ValueError("bad")

    @accessor
    def cell(self):
        return self.raw
    original=cell

    @cell.setter
    def cell(self, supplied):
        if supplied is self.problem:
            raise supplied
        self.seen=self
        self.raw=supplied+1
    middle=cell

    @cell.setter
    def cell(self, supplied):
        if supplied is self.problem:
            raise supplied
        self.seen=self
        self.raw=supplied+100
    current=cell
