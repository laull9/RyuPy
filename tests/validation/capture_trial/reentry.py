# 同一调用点在实参中递归重绑；展开后每层仍消费进入前的目标。
class Worker:
    def work(self, value):
        print("old", value)


def middle(self, value):
    print("middle", value)


def last(self, value):
    print("last", value)


def arg(n):
    print("arg", n)
    if n == 2:
        Worker.work = middle
        invoke(1)
    if n == 1:
        Worker.work = last
        invoke(0)
    return n


def invoke(n):
    obj.work(arg(n))


def reset():
    print("reset")
    Worker.work = middle
    return 3


obj = Worker()
invoke(2)
invoke(0)
obj.work(value=reset())
obj.work(value=4)
