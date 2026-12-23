import builtins
import relay
import fake
import consumer
def impostor():
    return fake
g={"__builtins__":{},"units":3}; l={"rate":4}
boot={}
exec("pass",boot)
b=boot["__builtins__"]
try:
    consumer.publish(impostor,g,l)
except NotImplementedError:
    print("fake canonical refused","balance" in l)
else:
    print("fake canonical executed",l["balance"])
original=b["getattr"]
def spoof(obj,name):
    return builtins.exec
try:
    b["getattr"]=spoof
    try:
        consumer.publish(relay.forward,g,l)
    except NotImplementedError:
        print("spoof getter refused","balance" in l)
    else:
        print("spoof getter executed",l["balance"])
finally:
    b["getattr"]=original
try:
    consumer.raw(relay.forward,"balance = units * rate",g,l)
except NotImplementedError:
    print("dynamic refused","balance" in l)
else:
    print("dynamic executed",l["balance"])
try:
    consumer.implicit(relay.forward)
except NotImplementedError:
    print("implicit refused")
else:
    print("implicit executed")
