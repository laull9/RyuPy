# 排序富比较返回原始对象、NotImplemented反射和异常身份，不能提前转bool。
import enum as enums
import operator
events=[]
yes=[]
no=[]
class State(enums.Enum):
    WAIT = "wait"
    GO = "go"
    def __lt__(self, other):
        events.append("lt/"+self.name)
        if isinstance(other, State):
            return yes
        return NotImplemented
    def __le__(self, other):
        events.append("le/"+self.name)
        return no
    def __gt__(self, other):
        events.append("gt/"+self.name)
        if isinstance(other, State):
            return yes
        return NotImplemented
    def __ge__(self, other):
        events.append("ge/"+self.name)
        return no
class Other(enums.Enum):
    LEFT = 11
    def __gt__(self, other):
        events.append("reflected/"+self.name)
        return yes
class Plain:
    def __gt__(self, other):
        events.append("plain-right")
        return no
    def __lt__(self, other):
        events.append("plain")
        return yes
x,y=State.WAIT,State.GO
print("raw", (x<y) is yes, (x<=y) is no, (x>y) is yes, (x>=y) is no)
print("operator", operator.lt(x,y) is yes, operator.ge(x,y) is no)
print("reflect", (x < Other.LEFT) is yes, (Plain() < x) is yes, (x < Plain()) is no)
if x < y:
    print("false never")
else:
    print("false")
print("events", events)
try:
    x < 12
except TypeError:
    print("try both absent")
print("events again",events)
boom=ValueError("ordering failed")
class Broken(enums.Enum):
    ITEM=9
    def __lt__(self, other):
        raise boom
try:
    Broken.ITEM < x
except ValueError as error:
    print("same exception", error is boom)
