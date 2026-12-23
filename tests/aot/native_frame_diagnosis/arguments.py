import sys
events=[]
class Depth:
    def __index__(self):
        events.append("index")
        events.append(sys._getframe().f_code.co_name)
        return 1
class BadIndex:
    def __index__(self):
        events.append("badindex")
        return "wrong"
class RaisingIndex:
    def __index__(self):
        events.append("raising")
        raise ValueError("index failed")
def probe(tag,depth):
    events.clear()
    try:
        frame=sys._getframe(depth)
        print(tag,frame.f_code.co_name,events)
    except (AttributeError,TypeError,ValueError,OverflowError,NotImplementedError) as error:
        print(tag,type(error).__name__,str(error),events)
probe("zero",0)
probe("negative",-1)
probe("one",1)
probe("bool",True)
probe("deep",5000)
probe("overflow",1<<50)
probe("negative overflow",-(1<<50))
probe("float",1.0)
probe("none",None)
probe("string","1")
probe("index",Depth())
probe("badindex",BadIndex())
probe("raising",RaisingIndex())
try:
    sys._getframe(depth=0)
except (AttributeError,TypeError,NotImplementedError) as error:
    print("keyword",type(error).__name__,str(error))
try:
    sys._getframe(0,1)
except (AttributeError,TypeError,NotImplementedError) as error:
    print("arity",type(error).__name__,str(error))
