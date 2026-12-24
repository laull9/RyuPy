import initial
from use import Pair,Child
old=initial.value
print("identity",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)
print("mro",Child().path(),Child().peer())
print("content",old)
Child.alias.append(4)
old[0]=9
print("mutation",Pair.captured,initial.value)
initial.value=[8,7]
print("module-rebind",Child.alias is old,Pair.captured is old,initial.value is old)
Pair.captured=initial.value
print("class-rebind",Child.captured is initial.value,Child.alias is old)
