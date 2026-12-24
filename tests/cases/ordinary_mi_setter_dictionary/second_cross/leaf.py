from bank import Root
from side import Side
from functools import cached_property
class Join(Side,Root):
    @cached_property
    def detail(self): return self.raw + 20
class Leaf(Join): pass
