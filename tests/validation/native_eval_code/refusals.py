# 故意区分未知源码/普通函数 code：不能按相同文件名、可打印的类型名或文本借用登记。
import builder
code=builder.token_plan()
operation=eval
functions={}
exec("def plain():\n    return 72",functions)
class Impostor:
    co_filename="lookup-schema.py"
    co_name="<module>"
g={"__builtins__":{"token":7},"events":[]}
for unknown in ["events.append(42)",functions["plain"].__code__,Impostor()]:
    try:
        ans=operation(unknown,g,{})
    except (NotImplementedError,TypeError) as e:
        print(type(e).__name__,g["events"])
    else:
        print("allowed",ans,g["events"])
owner={"__builtins__":{"token":55}}
exec(builder.callback_plan(),owner)
owner["__builtins__"]={"token":81}
try:
    owner["apply"](operation,code,owner)
except NotImplementedError:
    print("divergence refused","prefix" in owner,"value" in owner)
else:
    print("divergence selected",owner["value"])
