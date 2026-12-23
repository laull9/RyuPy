import origin
boot={}
exec("pass",boot)
b=boot["__builtins__"]
original=b["compile"]
seen=[]
def substitute(*args):
    seen.append(args)
    return 88
def change():
    b["compile"]=substitute
    return True
g={}
try:
    code=origin.plan(change)
    exec(code,g)
    print("capture",g["score"],origin.plan(change),seen,origin.saved_compile is original)
finally:
    b["compile"]=original
# Identical data crossing a source module boundary is not a compiler-issued executable capability.
d={}
try:
    origin.dynamic(origin.text,d)
except NotImplementedError:
    print("dynamic refused","score" in d,"__builtins__" in d)
else:
    print("dynamic",d["score"])
origin.original(d)
print("authorized",d["score"])
