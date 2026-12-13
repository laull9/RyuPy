# 属性返回另一个实例的绑定方法。不能复用前一轮的结果或把 self 换成代理。
class Worker:
    def work(self, value):
        print("worker", self is worker, value)


class Proxy:
    @property
    def work(self):
        print("get")
        return worker.work


def arg(n):
    print("arg", n)
    return n


worker = Worker()
proxy = Proxy()
for i in range(3):
    proxy.work(arg(i))
