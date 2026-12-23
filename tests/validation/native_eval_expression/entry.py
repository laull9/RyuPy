import formula
import runner
price=formula.price_schema()
g={"__builtins__":{},"quote":2,"multiplier":5,"adjustment":3}
l={"quote":11}
print("quote",runner.evaluate(price,g,l),runner.evaluate(price,g,{"quote":4}), sorted(g), l)
observed=[]
def select(flag):
    observed.append(flag)
    return flag
def convert(x):
    observed.append(x)
    return 2*x
def ready():
    return select(True)
def unavailable():
    return select(False)
sensor={"__builtins__":{},"convert":convert,"signal":4,"offset":3,"fallback":[12,15],"band":1}
print("sensor",runner.evaluate(formula.select_schema(ready),sensor,{}),runner.evaluate(formula.select_schema(unavailable),sensor,{}),observed)
same=formula.shared(True)
statement=formula.shared(False)
d={"__builtins__":{},"scale":7}
print("mode",same is statement,runner.evaluate(same,d,{}),runner.evaluate(statement,d,{}) is None,exec(same,d) is None,sorted(d))
c=formula.constants()
a=runner.evaluate(c,d,{})
b=runner.evaluate(c,d,{})
e=runner.evaluate(formula.constants(),d,{})
print("constant",a,a is b,a is e,a[1] is b[1],a[1] is e[1])
f=formula.failure()
try:
    runner.evaluate(f,d,{})
except NameError as err:
    frames=[];tb=err.__traceback__
    while tb is not None:
        if tb.tb_frame.f_code.co_filename=="failure-rule.py":
            frames.append((tb.tb_frame.f_code is f,tb.tb_lineno))
        tb=tb.tb_next
    # The actual expression frame is the issued code object, not a synthetic wrapper.
    print("trace",frames,"missing" in d)
boot={}
exec("pass",boot)
built=boot["__builtins__"];canonical=built["eval"]
def replacement(*args):
    observed.append((len(args),args[0] is same,args[1] is d))
    return 106
def change(code):
    built["eval"]=replacement
    return code
try:
    print("capture",runner.capture(change,same,d,{}),runner.evaluate(same,d,{}),observed[-1])
finally:
    built["eval"]=canonical
