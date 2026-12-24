import initial
from use import Pair,Child
old=initial.value
print("identity",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)
print("mro",Child().path(),Child().peer())
print("content",old[0] is initial.token,old[0].label,old[1])
Pair.captured.append("class")
Child().shared().append("instance")
print("mutation",old[1:],initial.value is old)
initial.value=["new"]
print("module-rebind",Pair.captured is old,Pair.alias is old,initial.value is old)
Pair.captured=initial.value
print("class-rebind",Child.captured is initial.value,Child.alias is old,Child.alias[0] is initial.token)
