# 独立入口：查找钩子早于参数；前端拒绝不算已运行。
def old(x):
    print("old")


class C:
    def __getattribute__(self, name):
        print("look", name)
        return old


def arg():
    print("arg")
    return 42


obj = C()
obj.f(arg())
