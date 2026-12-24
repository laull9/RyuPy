# 真实先冻结callable与receipt，生成器回调写入同一对象后仅本次调用保原语义。
import sys
events=[]
armed=True
def observe():
    events.append("callback")
    if armed:
        owner.builder=owner.builder
        events.append("same object write")
def builder(name):
    observe()
    events.append("builder")
    return name+" = base + 1"
def bridge(source,factory):
    events.append("bridge")
    return factory(source,"exported.generated.py","exec")
def issue(factory):
    return factory(builder("result"),"exported.generated.py","exec")
def execute(code):
    g={"base":10}
    l={}
    exec(code,g,l)
    return l["result"]
def probe(label):
    events.clear()
    try:
        c=issue(compile)
    except NotImplementedError:
        print(label,"refused",events)
    else:
        print(label,"compiled",execute(c),events)
owner=sys.modules["__main__"]
probe("already frozen")
armed=False
probe("next fresh capture")
def substitution(source,filename,mode):
    events.append(("replacement compile",filename,mode))
    return source
events.clear()
assert issue(substitution)=="result = base + 1"
print("replacement after revocation",events)
