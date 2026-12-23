# 非认证动态输入或不完整表达式语法不得借用已经链接的同样源码。
import formula
ok=formula.price_schema()
d={"__builtins__":{},"quote":11,"multiplier":5,"adjustment":3}
saved=eval
def late(source):
    return compile(source,"pricing-rule.py","eval")
try:
    late("quote * "+"multiplier + adjustment")
except NotImplementedError:
    print("unproven")
try:
    saved("quote * multiplier + adjustment",d)
except NotImplementedError:
    print("text",sorted(d))
def refuse(f):
    try:
        f()
    except NotImplementedError:
        print("refused")
def bad_statement():
    return compile("x=7","bad.py","eval")
def bad_multiline():
    return compile("(x+\n y)","bad.py","eval")
def bad_write():
    return compile("(x:=7)","bad.py","eval")
def bad_string():
    return compile("'value'","bad.py","eval")
for operation in [bad_statement,bad_multiline,bad_write,bad_string]:
    refuse(operation)
print("real",saved(ok,d))
