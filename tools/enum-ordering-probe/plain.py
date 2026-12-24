from enum import Enum, Flag
class Color(Enum):
    RED=1
    CRIMSON=RED
    BLUE=2
class Mask(Flag):
    A=1
    B=2
    AB=A|B
a=Color.RED
print("aliases",a is Color.CRIMSON,hash(a)==hash(Color.CRIMSON),a == Color.BLUE,Color(1) is a)
try:
    a < Color.BLUE
except TypeError:
    print("unordered")
print("flag", (Mask.A|Mask.B) is Mask.AB, Mask.AB.value, Mask.AB.name)
