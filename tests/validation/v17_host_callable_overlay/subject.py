# 真实普通源码，不观察自身globals，因此保原Legacy direct。
def stable(x:int)->int:
    return x+1
def inside(x:int)->int:
    return stable(x)
def same_target(x:int)->int:
    return x+2
def inside_same(x:int)->int:
    return same_target(x)
def dynamic(x):
    return ("old", x)
def inside_dynamic(x):
    return dynamic(x)
def solo(x:int)->int:
    return x+10
def replacement(x):
    return "host replacement"
