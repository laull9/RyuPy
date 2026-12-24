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
old=owner.builder
def replacement(name):
    events.append("replacement builder")
    return name+" = base + 1"
def compiler_replacement(source,filename,mode):
    events.append(("replacement compile",filename,mode))
    return source
owner.builder=replacement
assert owner.builder is replacement
events.clear()
assert issue(compiler_replacement)=="result = base + 1"
print("replacement actual",events)
probe("same text replacement")
owner.builder=old
assert owner.builder is old
probe("restored builder")
