import producer
import consumer
g={"__builtins__":{},"quantity":4}
l={"quantity":8}
producer.initialize(g,l)
for source in ["result = "+"quantity + 4","marker = 1"]:
    try:
        consumer.dynamic(source,g,l)
    except NotImplementedError:
        print("dynamic rejected","result" in l,"marker" in l)
try:
    consumer.implicit()
except NotImplementedError:
    print("implicit rejected")

try:
    producer.freeze("value="+str(0),"order-rule.py","exec")
except NotImplementedError:
    print("dynamic compile rejected")
try:
    consumer.evaluate("quantity+8",g,l)
except NotImplementedError:
    print("dynamic eval rejected")
