# 在类创建的实际位置，写目标函数本身而非类属性，也不能给两个函数取别名。
class Parent:
    """parent class"""
    def src(self):
        """parent"""
        return 1
    def dst(self):
        return 2
    old = dst
    before = dst.__doc__
    dst.__doc__ = src.__doc__
    after = dst.__doc__

print(Parent.before, Parent.after, Parent.__doc__)
print(Parent.dst is Parent.old, Parent.src is Parent.dst, Parent().dst())

class Child(Parent):
    def src(self):
        """child"""
        return 3
    def dst(self):
        return 4
    dst.__doc__ = src.__doc__

class Leaf(Child):
    pass

print(Leaf.dst is Child.dst, Parent.dst is Child.dst)
print(Parent.dst.__doc__, Leaf.dst.__doc__, Leaf().dst())

class View:
    def __init__(self, fn):
        self.fn = fn
        self.__doc__ = fn.__doc__
    def __get__(self, obj, owner):
        print("descriptor", obj is None)
        if obj is None:
            return self
        return self.fn(obj)

class Container:
    @View
    def left(self):
        """original"""
        return 5
    @View
    def right(self):
        return 6
    saved = right
    right.__doc__ = left.__doc__
    snapshot = right.__doc__

print(Container.snapshot)
# 在真实命名空间取原描述符，不调用类创建后的通用自定义绑定协议。
fields = Container.__dict__
print(fields["right"] is fields["saved"], fields["right"] is fields["left"])
print(fields["right"].__doc__, fields["right"].fn.__doc__, fields["right"].fn(Container()))
