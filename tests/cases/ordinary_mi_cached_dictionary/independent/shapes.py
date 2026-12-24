from functools import cached_property
class Left:
    @cached_property
    def value(self):
        return ["left"]
class Right:
    @cached_property
    def value(self):
        return ["right"]
class LR(Left,Right):
    pass
class RL(Right,Left):
    pass
