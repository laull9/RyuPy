import sys
import builtins
import producer
import relay
import consumer
boot={}
exec("pass",boot)
b=boot["__builtins__"]
print("identity",relay.forward() is sys.modules["builtins"],relay.function() is builtins.exec)
g={"__builtins__":{},"units":3,"price":10,"delta":2}; l={"rate":4,"quantity":7,"units":8}
consumer.publish(relay.forward,g,l)
consumer.indirect(relay.function(),g,l)
print("published",l["balance"],l["again"],"balance" in g)
seen=[]
def replacement(*args):
    seen.append(args)
    return 77
def change():
    b["compile"]=replacement
    return True
original=b["compile"]
try:
    first=consumer.prepare(relay.forward,change)
    exec(first,g,l)
    print("snapshot",l["tax"],consumer.prepare(relay.forward,change),seen)
finally:
    b["compile"]=original
price=consumer.quoted(relay.forward)
print("quoted",consumer.evaluate(relay.forward,price,g,l),consumer.evaluate(relay.forward,price,g,{"quantity":2}))
# Getter 自身在 receiver 求值前已经捕获，下一次才看到重绑。
get=b["getattr"]
def getter_replacement(obj,name):
    seen.append(name)
    return replacement
def receiver_change():
    b["getattr"]=getter_replacement
    return relay.forward()
try:
    print("getter",consumer.quoted(receiver_change).co_filename,consumer.quoted(relay.forward),seen[-2:])
finally:
    b["getattr"]=get
