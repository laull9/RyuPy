# 跨模块公开槽与早先from-import真实函数值必须独立。
import subject
from subject import calculate as frozen

def replacement(x):
    subject.events.append("new")
    return x + 100

print(subject.inside(5), subject.events)
subject.events.clear()
assert subject.calculate is frozen
subject.calculate = replacement
assert subject.calculate is replacement
print(subject.inside(5), frozen(5), subject.events)
subject.events.clear()
subject.calculate = frozen
print(subject.inside(5), subject.events)
