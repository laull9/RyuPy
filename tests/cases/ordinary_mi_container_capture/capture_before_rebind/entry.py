import initial
old=initial.value
from use import Pair,Child
print("before",Pair.captured is old,Pair.alias is old,Child().shared() is old,initial.value is old)
old.append("saved")
initial.value.append("current")
print("objects",Pair.captured,Child.alias,initial.value)
