# 反射优先级、同类型抑制、实例属性遮蔽、求值先后与 NotImplemented。
token = [17]

class Left:
    def __matmul__(self, other):
        print("left")
        return token

    def __rmatmul__(self, other):
        print("inherited")
        return None

class Child(Left):
    pass

class Override(Left):
    def __rmatmul__(self, other):
        print("override")
        return self

class Decline(Left):
    def __rmatmul__(self, other):
        print("decline")
        return NotImplemented

class Empty:
    def __matmul__(self, other):
        print("empty")
        return NotImplemented

    def __rmatmul__(self, other):
        print("reflected")
        return self

class Broken:
    def __matmul__(self, other):
        print("raise")
        raise ValueError("slot")

def produce(label, value):
    print(label)
    return value

left = Left()
right = Override()
left.__matmul__ = 0
print((produce("a", left) @ produce("b", right)) is right)
print((left @ Child()) is token)
print((left @ Decline()) is token)
empty = Empty()
print((Empty() @ left) is None)
print((1 @ empty) is empty)
try:
    empty @ Empty()
except TypeError as exc:
    print(str(exc))
try:
    Broken() @ empty
except ValueError as exc:
    print(str(exc))
try:
    2 @ 3
except TypeError as exc:
    print(str(exc))

class Refuse(Empty):
    def __rmatmul__(self, other):
        print("once")
        return NotImplemented

class Absent:
    __matmul__ = None

try:
    empty @ Refuse()
except TypeError as exc:
    print(str(exc))
try:
    Absent() @ empty
except TypeError as exc:
    print(str(exc))
