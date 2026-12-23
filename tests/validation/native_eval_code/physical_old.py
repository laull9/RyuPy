# 老编译器也能确实发布本程序；不因名称在编译期报错而假称运行过旧 OneFile。
import builder
compiled=builder.token_plan()
boot={}
exec("pass",boot)
b=boot["__builtins__"]
callback=b.get("eval")
if callback is None:
    print("missing",compiled.co_name,compiled.co_filename)
else:
    target={"__builtins__":{"token":29}}
    result=callback(compiled,target)
    print("evaluated",result is None,target["value"],compiled.co_filename)
