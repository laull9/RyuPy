import sys
import history
boot={}
exec("pass",boot)
canonical=boot["__builtins__"]["exec"]
try:
    import issuer
except ValueError as err:
    print("failure",str(err),"issuer" in sys.modules,len(history.held))
history.fail=False
import issuer
old,new=history.held
print("identity",issuer.launch is canonical,old[4]()["launch"] is canonical,old[4]() is new[4](),issuer.initial)
def sample(ops,base,delta):
    g={"__builtins__":{},"base":base,"quantity":3,"offset":2}
    l={"delta":delta,"rate":4}
    result=ops[0](g,l)
    print("apply",result is None,l["result"],"result" in g)
    code=ops[1](True)
    print("code",ops[3](code,g,l) is None,l["value"],ops[3](ops[2](),g,l))
    return g,l
sample(old,5,6)
sample(new,7,9)
def rebound(*args):
    print("replacement",args[0],args[1]["base"],args[2]["delta"],len(args))
    return 66
ns=new[4]()
def attempt(label):
    g={"__builtins__":{},"base":2}; l={"delta":5}
    try:
        answer=new[0](g,l)
    except NotImplementedError:
        print(label,"revoked","result" in l)
    else:
        print(label,"called",answer,"result" in l)
ns["launch"]=canonical
attempt("same object")
# Old failed instance is unaffected by the write to the new instance.
g={"__builtins__":{},"base":8}; l={"delta":1}
old[0](g,l);print("old retained",l["result"])
issuer.launch=rebound
attempt("replacement")
new[5](canonical)
attempt("function write")
loader=issuer.__spec__.loader
history.before=True
try:
    loader.exec_module(issuer)
except ValueError:
    print("manual failure",issuer.launch is canonical)
attempt("failed execution")
history.before=False
loader.exec_module(issuer)
print("same state",issuer.current() is ns)
attempt("reissued")
ns.setdefault("launch",rebound)
attempt("setdefault")
ns.pop("launch")
ns["launch"]=canonical
attempt("pop and write")
loader.exec_module(issuer)
ns[(1,)]=99
attempt("non-string key")
ns.pop((1,))
history.fake=True
try:
    loader.exec_module(issuer)
except NotImplementedError:
    print("fake capture refused",issuer.launch is canonical)
else:
    print("fake capture ran",issuer.launch is canonical)
attempt("fake receiver")
history.fake=False
loader.exec_module(issuer)
try:
    issuer.dynamic("result = base + delta",{"base":1},{"delta":2})
except NotImplementedError:
    print("dynamic refused")
else:
    print("dynamic executed")
