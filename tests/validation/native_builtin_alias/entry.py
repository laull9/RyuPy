import sys
import builtins
import producer
import consumer
import proxy
boot={}
exec("pass",boot)
b=boot["__builtins__"]
print("identity",builtins is producer.native,builtins is consumer.native,builtins is sys.modules["builtins"],producer.publish is b["exec"],producer.freeze is b["compile"],consumer.evaluate is b["eval"])
g={"__builtins__":{"unit":5},"quantity":2,"price":8}; l={"quantity":7}
c=producer.prepare(True)
producer.initialize(g,l)
print("order",consumer.consume(c,g,l) is None,l["value"],l["base"],l["total"](4),l["total"].__globals__ is g,"base" in g)
signal={"__builtins__":{},"gain":3,"offset":1}; sc=producer.prepare_sensor()
print("sensor",consumer.via_module(sc,signal,{"signal":4}),consumer.consume(sc,signal,{"signal":6}))
consumer.direct(g,l)
print("direct",l["result"])
old=b["exec"]
def change(d):
    b["exec"]=proxy.exec
    return d
try:
    consumer.captured(change,g,l)
    consumer.direct(g,l)
    producer.initialize(g,l)
    print("snapshot",l["captured"],l["base"],proxy.seen)
finally:
    b["exec"]=old
old_module=consumer.native
old_producer=producer.native
try:
    consumer.native=proxy
    producer.native=proxy
    consumer.direct(g,l)
    print("proxy",producer.prepare_sensor(),proxy.seen[-2:],proxy.__name__==builtins.__name__)
finally:
    consumer.native=old_module
    producer.native=old_producer
