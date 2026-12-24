from enum import Enum, Flag
calls=[]
marker=[]
class Ordered(Enum):
    ONE=1
    def __lt__(self, other):
        calls.append("called")
        return marker
class Mask(Flag):
    A=1
a=Ordered.ONE
for other in (Mask.A,slice(0,1)):
    try:
        print("pair", (a < other) is marker)
    except NotImplementedError:
        print("blocked")
try:
    Ordered.__lt__=lambda self,other: marker
    print("class changed")
except NotImplementedError:
    print("class blocked")
print("calls",len(calls))
