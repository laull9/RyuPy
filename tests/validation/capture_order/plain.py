# 在同一调用点预热、实参中重绑、下一轮读取新目标。负对照：实参前已重绑。
class C:
    def f(self, x):
        print("old", x)


def replacement(self, x):
    print("next", x)


def arg(n):
    if n == 3:
        print("arg")
        C.f = replacement
    return n


obj = C()
for n in range(5):
    obj.f(arg(n))
obj.f(5)
