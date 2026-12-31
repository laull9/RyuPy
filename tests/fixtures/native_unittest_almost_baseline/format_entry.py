"""Ordinary TestCase format and bound override diagnostic on corrected primitive round."""
import sys
import unittest
events=[]
sentinel=ValueError("format sentinel")
case=unittest.TestCase()

class ShortCase(unittest.TestCase):
    longMessage=False

class OverrideCase(unittest.TestCase):
    def _formatMessage(self,msg,standardMsg):
        events.append("format")
        events.append(standardMsg)
        return "override: " + str(msg)

class RaisingCase(unittest.TestCase):
    def _formatMessage(self,msg,standardMsg):
        events.append("format-raise")
        raise sentinel

class Message:
    def __str__(self):
        events.append("str")
        return "message"
    def __bool__(self):
        events.append("bool")
        return True

class FalseMessage:
    def __str__(self):
        events.append("str-false")
        return "false-message"
    def __bool__(self):
        events.append("bool-false")
        return False

class BadMessage:
    def __str__(self):
        events.append("str-raise")
        raise sentinel

class Long:
    def __bool__(self):
        events.append("long-bool")
        return True

def emit(tag,value):
    if isinstance(value, Message):
        print("ok",tag,"Message","same",value is message)
    else:
        print("ok",tag,type(value).__name__,repr(value))

def fail(tag,exc):
    print("error",tag,type(exc).__name__,str(exc),"same",exc is sentinel)

message=Message()

def apply(tag, target, mode, arg, a=1, b=2, delta=None, places=None):
    events.clear()
    try:
        if mode=="direct":
            value=target._formatMessage(arg,"standard")
        elif mode=="saved":
            f=target._formatMessage
            value=f(arg,"standard")
        elif mode=="base":
            value=unittest.TestCase._formatMessage(target,arg,"standard")
        elif mode=="keyword":
            value=target._formatMessage(standardMsg="standard",msg=arg)
        elif mode=="almost":
            value=target.assertAlmostEqual(a,b,places=places,msg=arg,delta=delta)
        else:
            value=target.assertNotAlmostEqual(a,b,places=places,msg=arg,delta=delta)
        emit(tag,value)
    except Exception as exc:
        fail(tag,exc)
    print("events",tag,repr(events))

def direct():
    emit("class-default",getattr(unittest.TestCase,"longMessage","absent"))
    emit("instance-default",getattr(case,"longMessage","absent"))
    emit("subclass-default",getattr(ShortCase,"longMessage","absent"))
    emit("subinstance-default",getattr(ShortCase(),"longMessage","absent"))
    for i,arg in enumerate((None,"","oops",0,42,False,message,FalseMessage(),BadMessage())):
        apply("true-"+str(i),case,"direct",arg)
    short=ShortCase()
    for i,arg in enumerate((None,"","oops",0,42,False,message,FalseMessage())):
        apply("false-"+str(i),short,"direct",arg)
    case.longMessage=False
    apply("instance-false",case,"direct","oops")
    case.longMessage=True
    apply("instance-true",case,"direct","oops")
    case.longMessage=Long()
    apply("instance-custom-bool",case,"direct","oops")
    del case.longMessage
    emit("instance-after-del",getattr(case,"longMessage","absent"))
    apply("saved",case,"saved","oops")
    apply("base",OverrideCase(),"base","oops")
    apply("keyword",case,"keyword","oops")
    apply("override-direct",OverrideCase(),"direct","oops")
    apply("override-raised",RaisingCase(),"direct","oops")

def assertion_format():
    for mode in ("almost","not"):
        fail_b=2 if mode=="almost" else 1
        pass_b=1 if mode=="almost" else 2
        for i,target in enumerate((case,ShortCase(),OverrideCase(),RaisingCase())):
            apply(mode+"-failure-"+str(i),target,mode,"oops",1,fail_b)
            apply(mode+"-success-"+str(i),target,mode,"oops",1,pass_b)
            apply(mode+"-delta-failure-"+str(i),target,mode,"oops",1,fail_b,delta=0.1)
        apply(mode+"-empty",ShortCase(),mode,"",1,fail_b)
        apply(mode+"-none",ShortCase(),mode,None,1,fail_b)
        apply(mode+"-message-str",case,mode,message,1,fail_b)
        apply(mode+"-message-raise",case,mode,BadMessage(),1,fail_b)
        apply(mode+"-override-conflict",OverrideCase(),mode,"oops",1,2,delta=0.1,places=2)
    # Independent ordinary override and truth/str control; not assertion emulation.
    apply("override-saved-control",OverrideCase(),"saved","oops")
    events.clear()
    try:
        emit("truth-control",bool(message))
        emit("str-control",str(message))
    except Exception as exc:
        fail("ordinary-control",exc)
    print("events ordinary-control",repr(events))

group=sys.argv[1]
if group=="direct":
    direct()
elif group=="assertion-format":
    assertion_format()
else:
    raise ValueError("unknown group")
print("finished",group)
