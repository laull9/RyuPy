# gcd/lcm 采用任意精度整数和真实类型级索引协议，不转float。
import math
events=[]
boom=ValueError("index failure")
class Index:
    def __init__(self,label,value):
        self.label=label
        self.value=value
    def __index__(self):
        events.append(self.label)
        return self.value
    def __int__(self):
        raise AssertionError("not __int__")
class Failure:
    def __index__(self):
        events.append("failure")
        raise boom
class IntOnly:
    def __int__(self):
        events.append("int called")
        return 7
class Invalid:
    def __index__(self):
        events.append("invalid")
        return "not int"
class BadCallable:
    __index__=7
class Descriptor:
    def __get__(self, obj, owner):
        events.append(("get",obj is not None,owner is ViaDescriptor))
        return lambda: obj.value
class ViaDescriptor:
    __index__=Descriptor()
    def __init__(self,value):
        self.value=value
for name,f,initial in (("gcd",math.gcd,1),("lcm",math.lcm,0)):
    events.clear()
    x=Index("class slot",12)
    x.__index__=lambda: 999
    print(name,"all",f(Index("initial",initial),x,Index("last",-9)),events)
    events.clear()
    try:
        f(Index("before",initial),Failure(),Index("after",2))
    except ValueError as error:
        print(name,"same",error is boom,events)
    events.clear()
    try:
        f(Index("before",initial),IntOnly(),Index("after",2))
    except TypeError as error:
        print(name,"int-only",str(error),events)
    events.clear()
    try:
        f(Index("before",initial),Invalid())
    except TypeError as error:
        print(name,"invalid",str(error),events)
    try:
        f(BadCallable())
    except TypeError as error:
        print(name,"not callable",str(error))
    events.clear()
    print(name,"descriptor",f(ViaDescriptor(-6),Index("after",9)),events)
    events.clear()
    try:
        f(Index("argument",4),bad=1)
    except TypeError as error:
        print(name,"keywords",str(error),events)
