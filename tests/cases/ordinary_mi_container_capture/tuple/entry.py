import initial
from use import Pair,Child
old=initial.value
print("identity",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)
print("mro",Child().path(),Child().peer())
print("content",old[0] is initial.token,old[0].label,old[1] is initial.nested)
Child.alias[1].append("class")
print("mutation",initial.nested,Pair.captured[1])
initial.value=(None,)
print("module-rebind",Child.alias is old,Pair.captured is old,initial.value is old)
Pair.captured=initial.value
print("class-rebind",Child.captured is initial.value,Child.alias is old)
