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
def probe(label,n):
    events.clear()
    try:
        r=math.isqrt(n)
        print("R",label,"OK",r,type(r).__name__,events,sep="|")
    except Exception as e:
        print("R",label,"ERR",type(e).__name__,str(e),e is boom,events,sep="|")
for n in (0,1,2,3,4,8,9,10,15,16,17,False,True,2**53-1,2**53,2**53+1,2**63-1,2**63,2**64-1,2**64,2**64+1):
    probe(str(n),n)
for root in (2**32+3,2**64+7,2**100+17,2**512+1):
    for delta in (-1,0,1):
        probe(str(root)+" square "+str(delta),root*root+delta)
for n in (-1,-2**128,1.0,3.5,"9",None):
    probe(repr(n),n)
x=Index("class slot",81)
x.__index__=lambda: 999
probe("index",x)
probe("index negative",Index("negative",-9))
probe("index wide",Index("wide",2**128))
probe("failure",Failure())
probe("int only",IntOnly())
probe("invalid",Invalid())
for label in ("missing","extra","keyword"):
    events.clear()
    try:
        if label=="missing":
            r=math.isqrt()
        elif label=="extra":
            r=math.isqrt(Index("first",9),Index("second",16))
        else:
            r=math.isqrt(n=Index("keyword",9))
        print("B",label,"OK",r,events,sep="|")
    except Exception as e:
        print("B",label,"ERR",type(e).__name__,str(e),events,sep="|")
print("C","sqrt",math.sqrt(81),math.sqrt(2),sep="|")
