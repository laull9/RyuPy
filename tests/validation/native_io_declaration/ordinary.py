"""旧普通类热路径仍保留实际类型、实例、方法和显式分配语义。"""
class Base:
    def __init__(self, value):
        self.value = value
    def bump(self):
        return self.value + 1
class Child(Base):
    def bump(self):
        return super().bump() * 2
one = Child(4)
print(one.bump(), type(one) is Child, isinstance(one, Base), Child.__base__ is Base)
plain = object.__new__(Base)
plain.value = 9
print(plain.bump(), type(plain) is Base)
one.value = 10
print(one.bump(), plain.bump())
