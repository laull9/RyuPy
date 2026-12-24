from functools import cached_property
class Plain:
    def label(self):
        return "plain"
class Cache(Plain):
    @cached_property
    def value(self):
        return ["cache"]
    def read(self):
        return self.value
class Other(Plain):
    pass
class Join(Cache, Other):
    pass
