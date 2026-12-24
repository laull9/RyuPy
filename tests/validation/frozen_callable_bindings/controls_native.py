import behavior
import math

frozen = behavior.quote
behavior.quote = frozen
print(behavior.billing(7), behavior.quote is frozen, math.floor(6.25))
print(behavior.omitted(4))
behavior.defaulted = behavior.replacement
print(behavior.omitted(5))
old = behavior.paused()
print(next(old))
behavior.pause_target = behavior.replacement
print(old.send(6))
new = behavior.paused()
print(next(new), new.send(7))
behavior.additional = (42, 43)
print(behavior.additional)
