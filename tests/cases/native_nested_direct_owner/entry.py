from plugin import expose
import plugin
from typed import bump
one=expose()
two=plugin.register("audit")
print("events",one("open"),one("tick"),two("open"),bump(41))
print("owners",expose.__globals__ is plugin.namespace,one.__globals__ is two.__globals__,two.__globals__ is plugin.__dict__)
one.__globals__["version"]="changed"
print("live",one("done"),two("done"))
