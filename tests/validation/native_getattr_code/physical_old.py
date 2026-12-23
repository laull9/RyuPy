import builtins
boot={}
exec("pass",boot)
g={"amount":4}
try:
    getattr(builtins,"exec")("result = amount * 3",g)
except NotImplementedError:
    print("old getter refused")
else:
    print("getter",g["result"])
