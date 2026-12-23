# 真实参数顺序、编译器替换捕获与延迟语法异常；无任何业务库特化。
events=[]
fail_argument=False
class Stopped(Exception):
    pass
sentinel=Stopped("argument")
def builder(name):
    events.append("builder")
    return "ok=1\n"+name+"="
def second():
    events.append("second")
    if fail_argument:
        raise sentinel
    return "marker"
def bridge(source,marker,factory):
    events.append(("bridge",marker))
    return factory(source,"delayed.indirect.py","exec")
def issue(factory):
    return bridge(builder("bad"),second(),factory)
def replacement(source,filename,mode):
    events.append(("replacement",filename,mode))
    return source
assert issue(replacement)=="ok=1\nbad="
assert events==["builder","second",("bridge","marker"),("replacement","delayed.indirect.py","exec")]
print("replacement",events)
events.clear()
fail_argument=True
try:
    issue(compile)
except Stopped as error:
    assert error is sentinel and events==["builder","second"]
    print("argument failure",error is sentinel,events)
else:
    raise AssertionError("actual argument failure swallowed")
fail_argument=False
events.clear()
try:
    issue(compile)
except SyntaxError as error:
    assert error.filename=="delayed.indirect.py" and error.lineno==2 and error.offset==5
    assert events==["builder","second",("bridge","marker")]
    print("delayed syntax",error.filename,error.lineno,error.offset,events)
else:
    raise AssertionError("builder text did not fail at actual compile")
events.clear()
assert issue(replacement)=="ok=1\nbad="
print("recovered",events)
