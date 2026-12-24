import initial
old=initial.value
initial.value=["new"]
current=initial.value
from use import Pair,Child
print("after",Pair.captured is current,Pair.alias is current,Child().shared() is current,Pair.captured is old)
initial.value=["latest"]
current.append("saved")
old.append("old-saved")
print("objects",Pair.captured,Child.alias,old,initial.value)
