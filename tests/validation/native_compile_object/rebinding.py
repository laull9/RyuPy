# 真实内建字典变动必须决定下一次调用，代码表不得重建/恢复用户已经删除的键。
boot={}
exec("pass",boot)
built=boot["__builtins__"]
original=built["compile"]
def direct():
    return compile("result = 97","binding.py","exec")
events=[]
def instead(source,filename,mode):
    events.append("replacement")
    return source,filename,mode
compiled=direct()
built["compile"]=instead
print("builtin-rebound",direct(),events)
del built["compile"]
try:
    direct()
except NameError:
    print("builtin-deleted","compile" in built)
built["compile"]=original
def resolve(fn,source,file,mode):
    return fn(source,file,mode)
def argument(name,val):
    events.append(name)
    return val
print("argument-order",resolve(argument("target",instead),argument("source","r=8"),argument("file","literal.py"),argument("mode","other")),events)
def throwing():
    events.append("throw")
    raise ValueError("halt")
try:
    resolve(argument("target",instead),argument("source","r=8"),throwing(),argument("mode","other"))
except ValueError:
    print("argument-failure",events)
out={}
exec(compiled,out)
print("held",out["result"])
