import builtins as native
import history
import impostor
if history.before:
    raise ValueError("before capture")
receiver=impostor if history.fake else native
launch=getattr(receiver,"exec")
freeze=getattr(receiver,"compile")
resolve=getattr(receiver,"eval")
def apply(g,l):
    return launch("result = base + delta",g,l)
def plan(flag):
    return freeze("value = quantity * rate" if flag else "value=0","order-rule.py","exec")
def quote():
    return freeze("quantity * rate + offset","quote.py","eval")
def consume(code,g,l):
    return resolve(code,g,l)
def current():
    return globals()
def replace(value):
    global launch
    launch=value
def dynamic(source,g,l):
    return launch(source,g,l)
history.held.append((apply,plan,quote,consume,current,replace))
if history.fail:
    raise ValueError("first generation")
launch("initial = 27")
