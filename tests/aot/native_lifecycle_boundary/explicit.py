"""手动调用是可以重复、可抛错的普通方法；不是自动 finalization 的消费令牌。"""
events = []
class Gauge:
    def __init__(self, marker): self.marker = marker
    def __del__(self):
        events.append(self.marker)
        return 17
def exercise():
    item = Gauge("meter")
    method = item.__del__
    print("identity", type(method).__name__, method() == 17, Gauge.__del__(item) == 17)
    print("live", events)
exercise()
print("released",events)
