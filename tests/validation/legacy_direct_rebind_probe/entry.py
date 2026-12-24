# 真实Legacy入口公开函数替换/恢复及实际求值顺序；仅默认native程序，不涉及源码证明feature。
import sys
events=[]
def target(value):
    events.append(("original",value))
    return ("original",value)
def typed(value:int)->int:
    return value+1
def direct(value):
    return target(value)
def direct_typed(value:int)->int:
    return typed(value)
def replacement(value):
    events.append(("replacement",value))
    return ("replacement",value)
def replace_typed(value):
    events.append(("typed replacement",value))
    return value+100
def replace_typed_text(value):
    events.append(("typed text",value))
    return "unexpectedly legal Python value"
def report(label,action):
    events.clear()
    try:
        value=action()
    except (Exception,BaseException) as error:
        print(label,"raised",type(error).__name__,str(error),events)
    else:
        print(label,"returned",value,events)
owner=sys.modules["__main__"]
original=owner.target
original_typed=owner.typed
assert original is target and original_typed is typed
report("initial dynamic",lambda:direct(5))
report("initial typed",lambda:direct_typed(5))
owner.target=replacement
assert owner.target is replacement
report("actual selected dynamic",lambda:owner.target(5))
report("direct after dynamic rebind",lambda:direct(5))
owner.typed=replace_typed
assert owner.typed is replace_typed
report("actual selected typed",lambda:owner.typed(5))
report("direct after typed rebind",lambda:direct_typed(5))
owner.typed=replace_typed_text
report("actual selected typed text",lambda:owner.typed(5))
report("direct after typed text rebind",lambda:direct_typed(5))
owner.target=original
owner.typed=original_typed
owner.target=owner.target
owner.typed=owner.typed
report("same ref direct dynamic",lambda:direct(5))
report("same ref direct typed",lambda:direct_typed(5))
class Stopped(Exception):
    pass
sentinel=Stopped("argument failure")
def mutate_arg():
    events.append("argument writes")
    owner.target=replacement
    return 7
def fail_arg():
    events.append("argument raises after write")
    owner.target=replacement
    raise sentinel
def frozen_call():
    return target(mutate_arg())
def failed_call():
    return target(fail_arg())
owner.target=original
report("frozen target before arg write",frozen_call)
report("next dynamic after arg write",lambda:direct(7))
owner.target=original
events.clear()
try:
    failed_call()
except Stopped as caught:
    print("argument failure identity",caught is sentinel,events)
else:
    print("argument failure swallowed")
report("next dynamic after arg exception",lambda:direct(7))
owner.target=original
try:
    del owner.target
except (AttributeError,NotImplementedError) as err:
    print("legacy exported deletion refused",type(err).__name__)
else:
    report("direct after actual deletion",lambda:direct(5))
    owner.target=original
report("after restoration",lambda:direct(5))
