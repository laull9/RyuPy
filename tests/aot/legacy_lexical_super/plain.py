"""不含 super 的普通方法对照：对全部用户 PE 方法逐条比较 IL。"""
class Item:
    def apply(self, delta): return self.n + delta
class Special(Item):
    def apply(self, delta): return self.n - delta
def process(record, inputs):
    return [record.apply(x) for x in inputs]
for record in [Item(), Special()]:
    record.n = 10
    print(process(record, [2, 3, 5]))
