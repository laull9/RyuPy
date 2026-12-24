from functools import cached_property

class Root:
    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail
    @cached_property
    def value(self):
        self.calls += 1
        if self.fail:
            self.fail = False
            raise ValueError("retry")
        return [self.calls]

class Left(Root):
    def order(self):
        return "left"
class Right(Root):
    def order(self):
        return "right"
class Join(Right, Left):
    pass
