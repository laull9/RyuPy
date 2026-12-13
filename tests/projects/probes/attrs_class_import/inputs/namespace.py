"""当前类作用域只写自身；方法默认值读类体，普通方法全局读模块。"""
sys = "global"


class Space:
    old = sys
    import sys
    frozen = sys

    def snapshot(self, original=sys):
        return original is self.frozen, sys

    sys = "class"


print(Space.old, Space.sys, sys, Space.snapshot(Space()))
