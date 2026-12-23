"""数值与精确字符串单独编译；不因 admit 用户 writer 而改变普通输出代码生成。"""
def emit(n: int, flag: bool, f: float, text: str) -> None:
    print(n,flag,f,text)
emit(7,True,1.25,"direct")
