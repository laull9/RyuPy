import initial
from use import Pair,Child
old=initial.value
print("identity",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)
print("mro",Child().path(),Child().peer())
print("content",old["token"] is initial.token,old["token"].label,old["nested"] is initial.nested)
Child.alias["nested"].append("class")
Pair.captured["new"]="entry"
print("mutation",initial.nested,initial.value["new"],list(old))
initial.value={}
print("module-rebind",Child.alias is old,Pair.captured is old,initial.value is old)
Pair.captured=initial.value
print("class-rebind",Child.captured is initial.value,Child.alias is old)
