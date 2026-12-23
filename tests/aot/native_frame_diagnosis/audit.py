import sys
events=[]
def observed(event,args):
    if event=="sys._getframe":
        events.append(args[0])
def deny(event,args):
    if event=="sys._getframe":
        raise RuntimeError("audit denied")
try:
    sys.addaudithook(observed)
    f=sys._getframe()
    print("event",len(events),events[0] is f)
    try: sys._getframe(5000)
    except ValueError: print("invalid no event",len(events))
    sys.addaudithook(deny)
    try: sys._getframe()
    except RuntimeError as error: print("denied",str(error),len(events))
except (AttributeError,NotImplementedError) as error:
    print("missing audit",type(error).__name__,str(error))
