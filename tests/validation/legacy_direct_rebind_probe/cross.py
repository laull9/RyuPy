import subject
from subject import target as frozen
def replacement(value):
    subject.events.append(("subject replacement",value))
    return ("subject replacement",value)
def replace_typed(value):
    subject.events.append(("subject typed replacement",value))
    return value+100
def report(label,action):
    subject.events.clear()
    try:value=action()
    except (Exception,BaseException) as error:
        print(label,"raised",type(error).__name__,str(error),subject.events)
    else:print(label,"returned",value,subject.events)
old=subject.target
old_typed=subject.typed
assert old is frozen
report("subject initial dynamic",lambda:subject.direct(5))
report("subject initial typed",lambda:subject.direct_typed(5))
subject.target=replacement
subject.typed=replace_typed
assert subject.target is replacement and subject.typed is replace_typed
report("subject actual dynamic",lambda:subject.target(5))
report("subject internal direct dynamic",lambda:subject.direct(5))
report("frozen import value",lambda:frozen(5))
report("subject actual typed",lambda:subject.typed(5))
report("subject internal direct typed",lambda:subject.direct_typed(5))
subject.target=old
subject.typed=old_typed
report("subject restored dynamic",lambda:subject.direct(5))
report("subject restored typed",lambda:subject.direct_typed(5))
