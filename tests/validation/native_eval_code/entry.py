import builder
import consumer
code=builder.prepare()
def apply(g_price,l_price,default):
    g={"__builtins__":{"unit":default},"tax":g_price,"price":-1}
    l={"price":l_price}
    result=consumer.invoke(code,g,l)
    f=l["item"]
    print("order",result is None,l["first"],l["next_value"],f(5),f.__globals__ is g,"first" in g)
    return f
a=apply(4,60,1)
b=apply(7,90,2)
print("reuse",a is b,a.__code__ is b.__code__,a.__globals__ is b.__globals__)
bad={"__builtins__":{"unit":3}}
local={"price":81}
try:
    consumer.invoke(code,bad,local)
except NameError as err:
    tb=err.__traceback__; stack=[]
    while tb is not None:
        c=tb.tb_frame.f_code
        if c.co_filename=="order-schema.py":
            stack.append((c.co_name,c is code,c is local["item"].__code__,tb.tb_lineno))
        tb=tb.tb_next
    print("error",stack,local["first"],"next_value" in local,"first" in bad)
boot={}
exec("pass",boot)
built=boot["__builtins__"]
original=built["eval"]
args_seen=[]
def changed(*args):
    args_seen.append((len(args),args[0] is code,args[1] is g,args[2] is l))
    return 44
def change(value):
    built["eval"]=changed
    return value
g={"__builtins__":{"unit":10},"tax":7}; l={"price":12}
try:
    print("capture",consumer.captured(change,code,g,l) is None,l["next_value"],consumer.invoke(code,g,l),args_seen)
finally:
    built["eval"]=original
owner={"__builtins__":{"token":55}}
exec(builder.callback_plan(),owner)
d={}
print("inherited",owner["apply"](original,builder.token_plan(),d) is None,d["value"],d["__builtins__"] is owner["__builtins__"])
