import initial
from use import Pair,Child
old=initial.value
print("identity",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)
print("mro",Child().path(),Child().peer())
print("nested",Pair.captured[0] is initial.token,Child().shared()[0] is initial.token,initial.token.calls)
Pair.captured[0].calls=7
print("mutated",initial.token.calls,Child.alias[0] is initial.token)
