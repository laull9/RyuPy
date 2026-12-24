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
    return factory(builder("result"),"exported.generated.py","exec")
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
def ordinary_builder(name):
    return builder(name)
def substitution(source,filename,mode):
    events.append(("replacement compile",filename,mode))
    return source
owner.builder=owner.builder
probe("same reference builder write")
events.clear()
assert ordinary_builder("result")=="result = base + 1"
assert issue(substitution)=="result = base + 1"
print("ordinary and substitution after revocation",events)
