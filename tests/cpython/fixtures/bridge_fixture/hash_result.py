"""真实外部哈希返回值：不能通过转换协议、伪造的 __class__ 或短类型名识别整数。"""

events = []


def trap(self):
    events.append(1)
    raise AssertionError("a hash result must not invoke user slots")


class Wrapped(int):
    __hash__ = __int__ = __index__ = trap


class Pretender:
    __hash__ = __int__ = __index__ = trap
    __class__ = property(trap)


Pretender.__name__ = "int"


def sample(case, wrapped):
    n = (257, -1, 2**61 - 1, 2**63 - 1, -(2**63), 2**63, 2**150, -(2**150))[case]
    return Wrapped(n) if wrapped else n


def echo(value):
    return value


def oracle(value):
    class Owner:
        def __hash__(self):
            return value

    return hash(Owner())


def calls():
    return len(events)
