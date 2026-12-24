# 实际sys.modules中的活动入口与真实导出setter；不通过同名模拟对象。
import sys
events=[]
def builder(name):
    events.append("builder")
    return name+" = base + 1"
def bridge(source,factory):
    events.append("bridge")
    return factory(source,"exported.generated.py","exec")
def issue(factory):
    return bridge(builder("result"),factory)
def execute(code):
    g={"base":10}
    l={}
    exec(code,g,l)
    return l["result"]
def probe(label):
    events.clear()
    try:
        code=issue(compile)
    except NotImplementedError:
        print(label,"refused",events)
    else:
        print(label,"compiled",execute(code),events)
owner=sys.modules["__main__"]
assert owner.bridge is bridge and owner.builder is builder
probe("initial")
old=owner.bridge
def replacement(source,factory):
    events.append("replacement wrapper")
    return source,factory is compile
owner.bridge=replacement
assert owner.bridge is replacement
events.clear()
assert issue(compile)==("result = base + 1",True)
print("replacement actual",events)
owner.bridge=old
assert owner.bridge is old
probe("restored wrapper")
