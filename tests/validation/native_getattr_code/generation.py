import sys
import history
import consumer
boot={}
exec("pass",boot)
try:
    import owner
except ValueError:
    print("failed","owner" in sys.modules,len(history.held))
history.fail=False
import owner
old,new=history.held
g={"__builtins__":{},"units":3}; l={"rate":4}
consumer.publish(old,g,l)
print("old",old() is sys.modules["builtins"],old() is new(),l["balance"])
fresh={"rate":5}
try:
    consumer.publish(new,g,fresh)
except NotImplementedError:
    print("new refused","balance" in fresh)
else:
    print("new executed",fresh["balance"])
# CP allows replacement; the restricted native cache rejects it without changing canonical identity.
try:
    sys.modules["builtins"]=new()
except NotImplementedError:
    print("cache protected",old() is sys.modules["builtins"])
else:
    print("cache changed",old() is sys.modules["builtins"])
    sys.modules["builtins"]=old()
