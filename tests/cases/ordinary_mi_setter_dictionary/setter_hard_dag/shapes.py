from functools import cached_property
class Invalidator:
    def __set__(self, receiver, value):
        if value == "bad":
            raise ValueError("invalid")
        mapping = receiver.__dict__
        mapping["raw"] = value
        if "summary" in mapping:
            del mapping["summary"]

class Root:
    field = Invalidator()
    alias = field
    other = Invalidator()
    def __init__(self, initial=2):
        self.calls = 0
        self.field = initial
    @cached_property
    def summary(self):
        self.calls += 1
        return [self.raw, self.calls]
    def read(self):
        return self.summary

class Left(Root):
    def order(self): return "left"
class Right(Root):
    def order(self): return "right"
class Join(Left,Right): pass
