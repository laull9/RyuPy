import ledger
from typed import bump
try:
    import plugin
except ValueError:
    print("transient",ledger.epoch)
old=ledger.saved
old_map=old.__globals__
print("old-before",old("open"),old_map["version"],bump(41))
import plugin
fresh=plugin.callback
print("retry",old is not fresh,old("tick"),fresh("tick"),ledger.epoch)
print("maps",old_map is not fresh.__globals__,fresh.__globals__ is plugin.namespace)
old_map["version"]="recovered-old"
print("live",old("done"),fresh("done"))
