# 现有原生容器/普通类、保存异常方法及无动态重绑的直接调用。
class Example:
    def calc(self, x):
        return x+1
class Error(ValueError):
    def calc(self, x):
        return self.args[0]+x
e=Error("n")
other=Example()
method=e.calc
print(other.calc(4), e.calc("x"), method("y"))
print([1,2].count(1), {"key":9}.get("key"), " abc ".strip())
try:
    raise e
except ValueError as err:
    print(err is e, str(err), err.__traceback__ is not None)
