# 正常取值、参数抛错、属性抢先抛错各自留痕。
def old(x):
    print("old")


def replacement(x):
    print("next")


class C(str):
    @property
    def f(self):
        print("get")
        if mode == 2:
            raise KeyError("getter")
        return state[0]


def arg():
    print("arg")
    state[0] = replacement
    if mode:
        raise ValueError("argument")
    return 42


obj = C()
state = [old]
for mode in range(3):
    print("case", mode)
    state[0] = old
    try:
        obj.f(arg())
    except KeyError:
        print("KeyError")
    except ValueError:
        print("ValueError")
