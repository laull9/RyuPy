import sys
import operator as op
from functools import reduce

events=[]
marker=object()
problem=ValueError("slot failed")
class Left:
    def __and__(self, other):
        events.append("and")
        return NotImplemented
    def __or__(self, other):
        events.append("or")
        return NotImplemented
    def __xor__(self, other):
        events.append("xor")
        return NotImplemented
    def __iand__(self, other):
        events.append("iand")
        return marker
    def __ior__(self, other):
        events.append("ior")
        return NotImplemented
    def __ixor__(self, other):
        events.append("ixor")
        return NotImplemented
    def __pos__(self):
        events.append("pos")
        return marker
class Right:
    def __rand__(self, other):
        events.append("rand")
        return marker
    def __ror__(self, other):
        events.append("ror")
        return marker
    def __rxor__(self, other):
        events.append("rxor")
        return marker
class Bad:
    def __and__(self, other):
        events.append("bad_and")
        raise problem
    def __ior__(self, other):
        events.append("bad_ior")
        raise problem
    def __pos__(self):
        events.append("bad_pos")
        raise problem
class Empty:
    pass

def emit(label, f):
    try:
        v=f()
        print(label,"ok",type(v).__name__,repr(v))
    except Exception as exc:
        print(label,"error",type(exc).__name__,str(exc))

def direct(name,a,b=None):
    if name=="and_": return a&b
    if name=="or_": return a|b
    if name=="xor": return a^b
    if name=="iand":
        a&=b
        return a
    if name=="ior":
        a|=b
        return a
    if name=="ixor":
        a^=b
        return a
    if name=="pos": return +a

def calc(name,a,b=None):
    if sys.argv[1] in ("syntax","callback_syntax"):
        return direct(name,a,b)
    if name=="pos": return getattr(op,name)(a)
    return getattr(op,name)(a,b)

def boolrow(name,a,b):
    v=calc(name,a,b)
    return (type(v).__name__,v,v is True,v is False)

def posrow(a):
    v=calc("pos",a)
    return (type(v).__name__,v,v is a,v is True,v is False)

def eventrow(label,name,a,b=None):
    events.clear()
    emit(label,lambda: calc(name,a,b) is marker)
    print(label+":events",repr(events))

def errrow(label,name,a,b=None):
    events.clear()
    try:
        v=calc(name,a,b)
        print(label,"unexpected",repr(v))
    except Exception as exc:
        print(label,"error",type(exc).__name__,str(exc),exc is problem)
    print(label+":events",repr(events))

def group():
    arm=sys.argv[1]
    if arm in ("numeric","syntax"):
        for name in ["and_","or_","xor","iand","ior","ixor"]:
            for a in [False,True]:
                for b in [False,True]:
                    emit(name+":"+str(a)+":"+str(b), lambda: boolrow(name,a,b))
            for label,a,b in [
                ("left_bool",True,6),("right_bool",6,True),
                ("left_false",False,-5),("right_false",-5,False),
                ("wide",10**40+17,-10**35),("negative",-13,7),
                ("invalid",1.5,2)]:
                emit(name+":"+label,lambda: calc(name,a,b))
        for label,value in [("pos_true",True),("pos_false",False),("pos_int",3),
                            ("pos_large",10**55),("pos_float",-0.0),("pos_complex",1+2j)]:
            emit(label,lambda: posrow(value))
    elif arm in ("callbacks","callback_syntax"):
        l=Left()
        r=Right()
        for name in ["and_","or_","xor","iand","ior","ixor"]:
            eventrow(name,name,l,r)
        eventrow("pos","pos",l)
        errrow("and_error","and_",Bad(),r)
        errrow("ior_error","ior",Bad(),r)
        errrow("pos_error","pos",Bad())
        errrow("missing_pos","pos",Empty())
    elif arm=="alias_binding":
        for name,alias in [("and_","__and__"),("or_","__or__"),("xor","__xor__"),
                           ("iand","__iand__"),("ior","__ior__"),("ixor","__ixor__"),("pos","__pos__")]:
            emit(name+":alias",lambda:getattr(op,name) is getattr(op,alias))
            emit(name+":empty",lambda:getattr(op,name)())
            emit(name+":too_many",lambda:getattr(op,name)(1,2,3))
            emit(name+":keyword",lambda:getattr(op,name)(a=1,b=2))
    elif arm=="functional":
        emit("reduce_or",lambda:reduce(op.or_,[1,2,4],0))
        emit("reduce_and",lambda:reduce(op.and_,[7,6,3]))
        emit("reduce_xor",lambda:reduce(op.xor,[1,2,3]))
        emit("map_pos",lambda:list(map(op.pos,[False,True,-3,2.5])))
group()
