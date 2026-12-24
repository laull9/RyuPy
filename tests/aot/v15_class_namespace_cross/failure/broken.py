import journal
Owner="old"
local=9
def peek():
    return Owner
journal.callbacks.append(peek)
def capture(n,value):
    journal.events.append((n,value,peek()))
    if n==2:
        raise ValueError("stop")
    return n+value
class Owner:
    import math as local
    values=(*tuple(capture(n,local) for n in (1,2,3)),int(local.sqrt(16)))
