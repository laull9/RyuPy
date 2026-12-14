class Parent:
    def __setattr__(self, key, value):
        print("parent", type(self).__name__, key, value)
        super().__setattr__(key, value + 1)
class Child(Parent):
    def __setattr__(self, key, value):
        print("child", type(self).__name__, key, value)
        super().__setattr__(key, value + 2)
c = Child()
c.x = 7
print(c.x)
